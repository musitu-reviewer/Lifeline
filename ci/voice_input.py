"""Fixed synthetic speech corpus only; no microphone, uploaded audio or free-text input."""
import hashlib
import pathlib
import re
import subprocess
import tempfile
import wave

MODEL_SHA256='c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d'
CONTEXT='Hotel reception conversation about reservations, room availability, check-in, check-out, length of stay, guest folios, balances, invoices, and payments.'
PHRASES=('Which rooms are available now?','Which stays are overdue?','Show the guest folio.','Do not process a payment.','The reservation has been cancelled.','Please show the outstanding balance.','Do not check out this guest.','The receptionist needs a receipt.')

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def norm(text):
    return ' '.join(re.findall(r'[a-z0-9]+',text.lower()))

def run_corpus(root):
    root=pathlib.Path(root)
    cli=root/'whisper-cli'
    model=root/'small.en.bin'
    if not root.is_absolute() or root.is_symlink() or cli.is_symlink() or model.is_symlink() or not cli.is_file() or not model.is_file() or digest(model)!=MODEL_SHA256:
        raise ValueError('Exact local ASR payload required')
    records=[]
    with tempfile.TemporaryDirectory(prefix='lifeline-synthetic-asr-') as d:
        work=pathlib.Path(d)
        env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':d,'TMPDIR':d}
        def run(args):
            subprocess.run([str(x) for x in args],env=env,check=True,timeout=90,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def transcribe(audio,stem):
            run([cli,'-m',model,'-f',audio,'-l','en','-t','2','-nt','--prompt',CONTEXT,'-otxt','-of',stem])
            return stem.with_suffix('.txt').read_text().strip()
        for index,phrase in enumerate(PHRASES):
            for voice in ('en','en-us'):
                stem=work/f'{index}-{voice}'
                raw=stem.with_suffix('.raw.wav')
                audio=stem.with_suffix('.wav')
                run(['/usr/bin/espeak-ng','-v',voice,'-s','145','-w',raw,phrase])
                run(['/usr/bin/ffmpeg','-nostdin','-v','error','-i',raw,'-ar','16000','-ac','1','-c:a','pcm_s16le',audio])
                with wave.open(str(audio),'rb') as w:
                    if w.getframerate()!=16000 or w.getnchannels()!=1 or w.getsampwidth()!=2 or not 0<w.getnframes()<=480000:
                        raise ValueError('Unexpected input audio')
                actual=transcribe(audio,stem)
                if norm(actual)!=norm(phrase):
                    raise ValueError('Synthetic speech transcript mismatch')
                records.append(dict(voice=voice,expected=phrase,actual=actual,exact_match=True,audio_sha256=digest(audio)))
        silent=work/'silent.wav'
        with wave.open(str(silent),'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0'*64000)
        silence=transcribe(silent,work/'silence')
        if silence not in ('','[BLANK_AUDIO]'):
            raise ValueError('Silence must abstain')
    return dict(records=records,silence_text=silence,exact_matches=len(records),model_sha256=MODEL_SHA256,
                engine_sha256=digest(cli),classification='SCOPED_FRESH_SYNTHETIC_ASR_NOT_RELEASE',
                external_network_isolation='NOT_ESTABLISHED',release_authorized=False)
