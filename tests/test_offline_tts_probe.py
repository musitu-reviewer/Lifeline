import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
import wave

path=Path(__file__).resolve().parents[1]/"hardware/offline_tts_fallback_probe.py"
spec=importlib.util.spec_from_file_location("offline_tts_probe",path)
probe=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class WaveEvidence(unittest.TestCase):
    def write_wave(self,path,samples,channels=1):
        with wave.open(str(path),"wb") as stream:
            stream.setnchannels(channels)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(struct.pack("<"+"h"*len(samples),*samples))

    def test_nonzero_bounded_pcm(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.wav"
            self.write_wave(p,[1000,-1000]*2000)
            result=probe.inspect_wav(p)
            self.assertEqual(result["duration_seconds"],0.5)
            self.assertEqual(result["rms"],1000)
            self.assertEqual(len(result["sha256"]),64)

    def test_silent_or_invalid_wave_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.wav"
            for samples,channels in [([0]*4000,1),([1000]*100,1),([1000]*8000,2)]:
                self.write_wave(p,samples,channels)
                with self.assertRaises(ValueError): probe.inspect_wav(p)
