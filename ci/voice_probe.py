"""Diagnostic-only synthetic TTS/ASR probe. Never authorizes customer release."""
import argparse
import json
import pathlib
import re
import subprocess
import tempfile
import time
import wave


def normalize(value):
    return ' '.join(re.findall(r"[a-z0-9]+", value.lower()))


def evaluate(rows):
    records = []
    for expected, actual in rows:
        e, a = normalize(expected), normalize(actual)
        records.append({'expected': expected, 'actual': actual,
                        'exact_match': bool(e) and e == a})
    return {'records': records, 'exact_match_pass': bool(records) and
            all(r['exact_match'] for r in records),
            'matched': sum(r['exact_match'] for r in records), 'total': len(records)}


def probe(model_dir):
    root = pathlib.Path(model_dir)
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+', str(root)):
        raise ValueError('Model directory must be an absolute simple path')
    hmm, dictionary, lm = (root / 'en-us', root / 'cmudict-en-us.dict', root / 'en-us.lm.bin')
    if not hmm.is_dir() or not dictionary.is_file() or not lm.is_file():
        raise ValueError('Local speech model incomplete')
    filters = (f'aresample=16000,apad=pad_dur=2,asr=rate=16000:hmm={hmm}'
               f':dict={dictionary}:lm={lm},ametadata=mode=print:file=-')
    phrases = ('Which rooms are available now?', 'Which stays are overdue?',
               'Show the guest folio.', 'Do not process a payment.')
    rows, timings = [], []
    with tempfile.TemporaryDirectory() as d:
        for i, phrase in enumerate(phrases):
            audio = pathlib.Path(d) / f'{i}.wav'
            start = time.monotonic()
            subprocess.run(['espeak', '-s', '145', '-w', str(audio), phrase],
                           check=True, timeout=30, capture_output=True)
            tts_ms = round((time.monotonic()-start)*1000, 2)
            with wave.open(str(audio), 'rb') as w:
                duration = w.getnframes()/w.getframerate()
                if not 0 < duration <= 30:
                    raise ValueError('Invalid synthesized audio duration')
            start = time.monotonic()
            output = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                                     '-i', str(audio), '-af', filters, '-f', 'null', '-'],
                                    check=True, timeout=60, capture_output=True, text=True)
            recognized = ' '.join(re.findall(r'^lavfi\.asr\.text=(.*)$', output.stdout, re.M))
            rows.append((phrase, recognized))
            timings.append({'tts_ms': tts_ms, 'asr_ms': round((time.monotonic()-start)*1000, 2),
                            'audio_duration_seconds': round(duration, 3)})
    return {**evaluate(rows), 'classification': 'SYNTHETIC_SPEECH_ENGINE_DIAGNOSTIC_NOT_RELEASE',
            'timings': timings, 'network_isolation_verified': False, 'human_speech': 'NOT_RUN',
            'physical_audio': 'NOT_RUN', 'application_integration': 'NOT_RUN', 'release_authorized': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model-dir', default='/usr/share/pocketsphinx/model/en-us')
    args = p.parse_args()
    result = probe(args.model_dir)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['exact_match_pass'] else 1)
