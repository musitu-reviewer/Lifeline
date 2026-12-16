"""Run only in an independently network-isolated, resource-limited synthetic host.
No model or binary acquisition; operator supplies locally pinned files. No live mic.
"""
import argparse, hashlib, json, pathlib, subprocess, tempfile, wave, time, os
STAGE="manifest"
def exact_room_utterance(text):
    # ASR may render an English number as a digit. Accept only these
    # two semantically identical forms of the fixed synthetic sentence.
    normalized=text.strip().casefold().rstrip(".").strip()
    return normalized in {"room seven is due","room 7 is due"}
def verify(path,expected):
    p=pathlib.Path(path)
    if p.is_symlink() or not p.is_file() or not isinstance(expected,str) or len(expected)!=64:
        raise ValueError("Pinned regular file required")
    with p.open("rb") as f: actual=hashlib.file_digest(f,"sha256").hexdigest()
    if actual!=expected: raise ValueError("Artifact hash mismatch")
    return str(p.resolve())
def run(args,env,inp=None):
    t=time.monotonic()
    # Fixed operator-provisioned binaries, no shell, bounded runtime.
    r=subprocess.run(args,input=inp,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    env=env,timeout=30,check=True)
    return round(time.monotonic()-t,3)
def main():
    global STAGE
    p=argparse.ArgumentParser()
    p.add_argument("manifest",type=pathlib.Path)
    p.add_argument("--synthetic-isolated-host",action="store_true",required=True)
    a=p.parse_args()
    m=json.loads(a.manifest.read_text())
    required={"whisper_cli","whisper_model","piper_cli","piper_voice","piper_voice_config","ffmpeg"}
    if set(m)!=required: raise ValueError("Exact artifact manifest required")
    files={k:verify(m[k]["path"],m[k]["sha256"]) for k in required}
    if files["piper_voice_config"]!=files["piper_voice"]+".json":
        raise ValueError("Expected adjacent pinned Piper configuration")
    with tempfile.TemporaryDirectory(prefix="lifeline-voice-synthetic-") as d:
        root=pathlib.Path(d); wav=root/"speech.wav"; pcm=root/"pcm.wav"; stem=root/"transcript"
        env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","HOME":d,"TMPDIR":d}
        STAGE="tts"
        # The pinned Piper 1.9.2 CLI documents positional text after --.
        # Use the same fixed synthetic sentence; do not admit arbitrary input.
        tts=run([files["piper_cli"],"-m",files["piper_voice"],"-f",str(wav),"--","Room seven is due."],env)
        STAGE="tts_wave"
        with wave.open(str(wav)) as w:
            if not 0<w.getnframes()/w.getframerate()<15: raise ValueError("Unexpected synthetic speech")
        STAGE="conversion"
        convert=run([files["ffmpeg"],"-nostdin","-y","-i",str(wav),"-ar","16000","-ac","1","-c:a","pcm_s16le",str(pcm)],env)
        STAGE="asr"
        asr=run([files["whisper_cli"],"-m",files["whisper_model"],"-f",str(pcm),"-l","en","-otxt","-of",str(stem)],env)
        STAGE="transcript"
        text=(stem.with_suffix(".txt")).read_text().strip()
        if len(text)>256: raise ValueError("Unexpected transcription length")
        # Preserve synthetic probe facts only; no raw audio or transcript files remain.
        print(json.dumps({"classification":"SYNTHETIC","tts_seconds":tts,"conversion_seconds":convert,
            "asr_seconds":asr,"transcript":text,"exact_expected":exact_room_utterance(text),
            "host_isolation":"OPERATOR_ATTESTED_NOT_MEASURED","mic_speaker":"NOT_RUN"}))
if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,subprocess.SubprocessError,RuntimeError,wave.Error,KeyError,TypeError) as exc:
        # Do not log arbitrary subprocess output or environment. Stage and
        # exception class are sufficient to select the next corrective test.
        print(json.dumps({"classification":"SYNTHETIC","exact_expected":False,
                          "probe_error":True,"failed_stage":STAGE,
                          "exception_type":type(exc).__name__,"mic_speaker":"NOT_RUN"}))
        raise SystemExit(1) from None
