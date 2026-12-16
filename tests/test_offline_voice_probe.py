"""Component tests: mock only the external voice binaries, not the CLI verdict."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

spec = importlib.util.spec_from_file_location('voice_probe', Path(__file__).resolve().parents[1] / 'hardware/offline_voice_probe.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

class VoiceProbeVerdict(unittest.TestCase):
    def exercise(self, transcript):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            names = {'piper_cli':'piper', 'piper_voice':'voice.onnx', 'piper_voice_config':'voice.onnx.json', 'ffmpeg':'ffmpeg', 'whisper_cli':'whisper', 'whisper_model':'model.bin'}
            manifest = {}
            for key, name in names.items():
                path = root / name
                path.write_bytes(key.encode())
                manifest[key] = {'path':str(path), 'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
            config = root / 'manifest.json'
            config.write_text(json.dumps(manifest))
            def external(args, env, inp=None):
                if args[0] == str(root/'piper'):
                    with wave.open(args[args.index('-f')+1], 'wb') as out:
                        out.setparams((1,2,16000,16000,'NONE','not compressed'))
                        out.writeframes(b'\x00\x00'*16000)
                elif args[0] == str(root/'whisper'):
                    Path(args[args.index('-of')+1]+'.txt').write_text(transcript)
                return 0.01
            out = io.StringIO()
            with patch.object(sys, 'argv', ['probe', str(config), '--synthetic-isolated-host']), patch.object(probe, 'run', side_effect=external), contextlib.redirect_stdout(out):
                try:
                    result = probe.main()
                except SystemExit as exc:
                    result = exc.code
            return result, json.loads(out.getvalue())
    def test_wrong_transcript_fails_closed(self):
        result, report = self.exercise('Room eleven is due.')
        self.assertFalse(report['exact_expected'])
        self.assertEqual(result, 1)
        self.assertEqual(report['mic_speaker'], 'NOT_RUN')
    def test_expected_transcript_passes_only_synthetic_scope(self):
        result, report = self.exercise('Room seven is due.')
        self.assertEqual(result, 0)
        self.assertTrue(report['exact_expected'])
        self.assertEqual(report['host_isolation'], 'OPERATOR_ATTESTED_NOT_MEASURED')
    def test_empty_transcript_fails(self):
        result, report = self.exercise('')
        self.assertFalse(report['exact_expected'])
        self.assertEqual(result, 1)
