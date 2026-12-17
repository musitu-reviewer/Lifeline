"""Synthetic-only authoritative room-board speech rendering; not a production API."""
import hashlib
import re
import subprocess
import tempfile
import wave
from pathlib import Path

DIGITS = 'zero one two three four five six seven eight nine'.split()
TOOLS = {'rooms.list_available': 'Available rooms', 'stays.list_due': 'Overdue stays'}


def spoken_readback(answer):
    if not isinstance(answer, dict) or answer.get('mutation') is not False or answer.get('mode') != 'OFFLINE_TEXT_ONLY':
        raise ValueError('Read-only offline result required')
    if answer.get('status') == 'ABSTAIN':
        if set(answer) != {'status', 'mutation', 'mode'}:
            raise ValueError('Unexpected abstention payload')
        return 'I cannot answer that request.'
    tool, rooms = answer.get('tool'), answer.get('rooms')
    if (not isinstance(tool, str) or tool not in TOOLS or answer.get('authority') != 'Frappe room board'
            or not isinstance(answer.get('as_of'), str) or not answer['as_of']
            or not isinstance(rooms, list) or len(rooms) > 2
            or any(not isinstance(r, str) or not re.fullmatch(r'TEST-0[12]', r) for r in rooms)
            or len(set(rooms)) != len(rooms)):
        raise ValueError('Unexpected synthetic authoritative room result')
    labels = ['test ' + ' '.join(DIGITS[int(c)] for c in room[-2:]) for room in rooms]
    return TOOLS[tool] + ': ' + (', '.join(labels) if labels else 'none') + '.'


def synthesize(answer, asr_root=None):
    text = spoken_readback(answer)
    binary = Path('/usr/bin/espeak-ng')
    if not binary.is_file():
        raise ValueError('Provisioned offline speech engine missing')
    with tempfile.TemporaryDirectory(prefix='lifeline-synthetic-voice-') as folder:
        wav = Path(folder) / 'reply.wav'
        subprocess.run([str(binary), '-v', 'en', '-s', '145', '-w', str(wav), '--stdin'],
                       input=(text+'\n').encode('ascii'), check=True, timeout=20,
                       env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':folder,'TMPDIR':folder},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with wave.open(str(wav),'rb') as stream:
            rate, frames = stream.getframerate(), stream.getnframes()
            if stream.getnchannels()!=1 or stream.getsampwidth()!=2 or not 8000<=rate<=48000 or not 0.25<=frames/rate<=20:
                raise ValueError('Invalid synthetic output audio')
            data=stream.readframes(frames)
            if len(data)!=frames*2 or not any(data):
                raise ValueError('Silent or truncated output audio')
        transcription={}
        if asr_root is not None:
            from voice_input import digest, MODEL_SHA256, norm
            root=Path(asr_root)
            cli,model=root/'whisper-cli',root/'small.en.bin'
            if not root.is_absolute() or root.is_symlink() or any(p.is_symlink() or not p.is_file() for p in (cli,model)) or digest(model)!=MODEL_SHA256:
                raise ValueError('Exact local output-verification ASR payload required')
            env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':folder,'TMPDIR':folder}
            pcm=Path(folder)/'reply-16k.wav'; stem=Path(folder)/'observed'
            # No expected-answer prompt: independently transcribe generated WAV bytes.
            subprocess.run(['/usr/bin/ffmpeg','-nostdin','-v','error','-i',str(wav),'-ar','16000','-ac','1','-c:a','pcm_s16le',str(pcm)],env=env,check=True,timeout=20,capture_output=True)
            subprocess.run([str(cli),'-m',str(model),'-f',str(pcm),'-l','en','-t','2','-nt','-otxt','-of',str(stem)],env=env,check=True,timeout=90,capture_output=True)
            actual=stem.with_suffix('.txt').read_text().strip()
            transcription={'output_transcript':actual,'output_exact_match':norm(actual)==norm(text),'output_asr_model_sha256':MODEL_SHA256,'output_asr_engine_sha256':digest(cli),'output_pcm_sha256':digest(pcm)}
        return {**transcription,'text':text,'audio_sha256':hashlib.sha256(wav.read_bytes()).hexdigest(),
                'engine_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),
                'duration_seconds':round(frames/rate,3),'sample_rate':rate}
