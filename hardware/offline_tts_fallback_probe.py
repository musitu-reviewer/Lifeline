"""Synthetic eSpeak NG fallback audio qualification, not Tari voice acceptance.

Run with the signed Ubuntu package in an isolated, nonroot qualification
container. No user data, no persistent audio, no ASR, no LLM or device claims.
"""
import array
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import wave

TEXT="Room seven is due."
BINARY=Path("/usr/bin/espeak-ng")


def inspect_wav(path):
    with wave.open(str(path),"rb") as stream:
        rate=stream.getframerate()
        frames=stream.getnframes()
        if stream.getnchannels()!=1 or stream.getsampwidth()!=2 or not 8000<=rate<=48000 or not 0<frames<=rate*15:
            raise ValueError("Unexpected PCM format or size")
        raw=stream.readframes(frames)
    if len(raw)!=2*frames:
        raise ValueError("Truncated PCM")
    samples=array.array("h")
    samples.frombytes(raw)
    if sys.byteorder!="little": samples.byteswap()
    duration=frames/rate
    rms=math.sqrt(sum(n*n for n in samples)/frames)
    if not 0.25<=duration<=15 or rms<10:
        raise ValueError("Missing or invalid audible signal")
    return {"duration_seconds":round(duration,3),"sample_rate":rate,"frames":frames,"rms":round(rms,2),
            "sha256":hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    if os.getuid()==0 or os.environ.get("LIFELINE_SYNTHETIC_TTS")!="1":
        raise ValueError("Nonroot synthetic qualification only")
    if not BINARY.is_file():
        raise ValueError("Provisioned local speech fallback missing")
    with tempfile.TemporaryDirectory(prefix="lifeline-tts-") as directory:
        root=Path(directory)
        env={"PATH":"/usr/bin:/bin","HOME":directory,"TMPDIR":directory,"LANG":"C.UTF-8"}
        wav=root/"synthetic.wav"
        version=subprocess.run([str(BINARY),"--version"],env=env,check=True,capture_output=True,timeout=10,text=True).stdout.splitlines()[0]
        start=time.monotonic()
        subprocess.run([str(BINARY),"-v","en","-w",str(wav),"--stdin"],input=(TEXT+"\n").encode("ascii"),
                       env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
        elapsed=time.monotonic()-start
        evidence=inspect_wav(wav)
        print(json.dumps({"classification":"SYNTHETIC_LOCAL_TTS_FALLBACK_ONLY","engine":"eSpeak NG",
                          "engine_version":version[:200],"engine_sha256":hashlib.sha256(BINARY.read_bytes()).hexdigest(),
                          "elapsed_seconds":round(elapsed,3),"waveform":evidence,"asr":"NOT_RUN",
                          "llm":"NOT_RUN","physical_audio":"NOT_RUN","release_authorized":False},sort_keys=True))

if __name__=="__main__": main()
