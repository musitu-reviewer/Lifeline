"""Synthetic public-model qualification only. No application credentials, data, or tools."""
import hashlib,http.client,json,os,pathlib,re,subprocess,sys,time,urllib.request
from packaging.utils import parse_wheel_filename,canonicalize_name
ROOT=pathlib.Path("/work")
OUT=ROOT/"evidence"
OUT.mkdir(exist_ok=True)
PIN={
 "llm":{"repo":"unsloth/Qwen3.5-4B-GGUF","revision":"57b27af253a8de8f961058d404cafeff0ac602a5","filename":"Qwen3.5-4B-Q4_K_M.gguf","sha256":"00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4","license":"apache-2.0"},
 "asr":{"repo":"ggerganov/whisper.cpp","revision":"80da2d8bfee42b0e836fc3a9890373e5defc00a6","filename":"ggml-base.en.bin","sha256":"a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002","license":"mit"},
 "voice":{"repo":"rhasspy/piper-voices","revision":"b145f2ac26522d6a2ccde0164b7b0e48b1e3199c","filename":"en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx","license":"mit"}
}
SOURCE={"whisper.cpp":("ggml-org/whisper.cpp","96ec4d9823e9d0211944172da35f9f29134af990"),"llama.cpp":("ggml-org/llama.cpp","7b923e60af99239b876f33c192b736623ab573cf")}
PIPER="piper_tts-1.9.2-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.manylinux_2_28_x86_64.whl"
PIPER_SHA="d6a62533362dc536efba5a71723a53c12676466904bea0ffe0d9e731b2e212a5"
def require(ok,why):
    if not ok:raise RuntimeError(why)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(args,cwd=ROOT,timeout=900,env=None,log=None):
    start=time.monotonic()
    p=subprocess.run([str(a) for a in args],cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout)
    if log:(OUT/log).write_text(p.stdout)
    if p.returncode:print(p.stdout[-3000:],flush=True);raise SystemExit(p.returncode)
    return p.stdout,round(time.monotonic()-start,3)
def meta(url):
    with urllib.request.urlopen(url,timeout=60) as f:
        data=f.read(16*1024*1024+1)
    require(len(data)<=16*1024*1024,"Oversize metadata")
    return json.loads(data)
def get(url,p,expected=None,size=None,limit=4*1024**3):
    require(url.startswith("https://"),"HTTPS required")
    require(not p.exists(),"Existing acquisition path")
    n=0
    with urllib.request.urlopen(url,timeout=120) as f,p.open("xb") as w:
        require(f.geturl().startswith("https://"),"HTTPS redirect required")
        while chunk:=f.read(1024*1024):
            n+=len(chunk);require(n<=limit,"Acquisition size limit");w.write(chunk)
    require(size is None or n==size,"Publisher size mismatch")
    h=digest(p);require(expected is None or h==expected,"Publisher digest mismatch")
    return {"filename":p.name,"sha256":h,"size":n}
def model(k,entry):
    repo,rev=entry["repo"],entry["revision"]
    m=meta(f"https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true")
    require(m["sha"]==rev and m.get("cardData",{}).get("license")==entry["license"],"Model revision or declared license mismatch")
    names=[entry["filename"]]
    if k=="voice":names += [entry["filename"]+".json",str(pathlib.PurePosixPath(entry["filename"]).parent/"MODEL_CARD")]
    rows=[]
    for name in names:
        hits=[x for x in m["siblings"] if x["rfilename"]==name];require(len(hits)==1,"Pinned model file unavailable")
        f=hits[0];lfs=f.get("lfs") or {};p=ROOT/"models"/pathlib.PurePosixPath(name).name
        expected=entry.get("sha256") if name==entry["filename"] else None
        if expected:require(lfs.get("sha256")==expected,"Registry digest differs from independent pin")
        expected=expected or lfs.get("sha256")
        row=get(f"https://huggingface.co/{repo}/resolve/{rev}/{name}",p,expected,f.get("size"))
        if not expected:
            raw=p.read_bytes()
            git=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
            require(git==f.get("blobId"),"Git blob identity mismatch")
        rows.append(row)
    if k=="voice":require("public domain" in (ROOT/"models/MODEL_CARD").read_text().lower(),"Voice dataset terms need review")
    return {"repo":repo,"revision":rev,"declared_license":entry["license"],"files":rows}
def acquire():
    (ROOT/"models").mkdir();(ROOT/"wheels").mkdir()
    models={k:model(k,v) for k,v in PIN.items()}
    (OUT/"model-lock.json").write_text(json.dumps(models,indent=2))
    for name,(repo,commit) in SOURCE.items():
        d=ROOT/name;d.mkdir()
        run(["git","init","-q"],d)
        run(["git","fetch","--no-tags","--depth=1",f"https://github.com/{repo}.git",commit],d)
        run(["git","checkout","--detach","FETCH_HEAD"],d)
        require(run(["git","rev-parse","HEAD"],d)[0].strip()==commit,"Source commit mismatch")
    p=ROOT/"wheels"/PIPER
    get(f"https://github.com/OHF-Voice/piper1-gpl/releases/download/v1.9.2/{PIPER}",p,PIPER_SHA,limit=100*1024**2)
    run([sys.executable,"-m","pip","--isolated","download","--only-binary=:all:","--index-url","https://pypi.org/simple","--dest",ROOT/"wheels",p],timeout=600)
    rows=[]
    for p in sorted((ROOT/"wheels").glob("*.whl")):
        name,version,_,_=parse_wheel_filename(p.name)
        if p.name!=PIPER:
            m=meta(f"https://pypi.org/pypi/{name}/{version}/json")
            require(canonicalize_name(m["info"]["name"])==name,"Wheel package identity mismatch")
            matches=[x for x in m["urls"] if x["filename"]==p.name and not x.get("yanked")]
            require(len(matches)==1 and matches[0]["digests"]["sha256"]==digest(p) and matches[0]["size"]==p.stat().st_size,"Wheel hash mismatch")
        else:require(digest(p)==PIPER_SHA,"Piper wheel mismatch")
        rows.append({"filename":p.name,"sha256":digest(p),"size":p.stat().st_size})
    (OUT/"wheel-lock.json").write_text(json.dumps(rows,indent=2))
def test():
    for k,v in json.loads((OUT/"model-lock.json").read_text()).items():
        for f in v["files"]:require(digest(ROOT/"models"/f["filename"])==f["sha256"],"Model changed")
    for name,(_,commit) in SOURCE.items():
        d=ROOT/name
        require(run(["git","rev-parse","HEAD"],d)[0].strip()==commit,"Source changed")
        require(not run(["git","status","--porcelain","--untracked-files=no"],d)[0].strip(),"Source tree changed")
    for name,target in [("whisper.cpp","whisper-cli"),("llama.cpp","llama-server")]:
        d=ROOT/name
        opts=["-DBUILD_SHARED_LIBS=OFF","-DGGML_NATIVE=OFF","-DCMAKE_BUILD_TYPE=Release"]
        if name=="llama.cpp":opts+=["-DLLAMA_CURL=OFF","-DLLAMA_BUILD_TESTS=OFF","-DLLAMA_BUILD_EXAMPLES=ON","-DLLAMA_BUILD_SERVER=ON"]
        else:opts+=["-DWHISPER_BUILD_TESTS=OFF","-DWHISPER_BUILD_EXAMPLES=ON"]
        run(["cmake","-S",d,"-B",d/"build","-G","Ninja",*opts],timeout=300,log=name+"-configure.log")
        run(["cmake","--build",d/"build","--target",target,"-j","2"],timeout=2400,log=name+"-build.log")
    run([sys.executable,"-m","venv",ROOT/"venv"])
    py=ROOT/"venv/bin/python"
    rows=json.loads((OUT/"wheel-lock.json").read_text())
    lines=[]
    for row in rows:
        p=ROOT/"wheels"/row["filename"];require(digest(p)==row["sha256"],"Wheel changed")
        lines.append(p.as_uri()+" --hash=sha256:"+row["sha256"])
    req=ROOT/"requirements.txt";req.write_text("\n".join(lines)+"\n")
    run([py,"-m","pip","--isolated","install","--no-index","--no-deps","--require-hashes","-r",req])
    run([py,"-m","pip","check"])
    paths={"whisper_cli":ROOT/"whisper.cpp/build/bin/whisper-cli","whisper_model":ROOT/"models/ggml-base.en.bin","piper_cli":ROOT/"venv/bin/piper","piper_voice":ROOT/"models/en_US-ljspeech-medium.onnx","piper_voice_config":ROOT/"models/en_US-ljspeech-medium.onnx.json","ffmpeg":pathlib.Path("/usr/bin/ffmpeg")}
    manifest={k:{"path":str(p),"sha256":digest(p)} for k,p in paths.items()}
    p=ROOT/"voice-manifest.json";p.write_text(json.dumps(manifest,indent=2))
    # Preserve the transcript comparison even if it fails; the speech and
    # text inference gates are independent and neither can waive the other.
    speech={"classification":"SYNTHETIC","exact_expected":False,"physical_audio":"NOT_RUN",
            "network_isolation":"DOCKER_NETWORK_NONE","probe_error":True}
    voice=subprocess.run([sys.executable,"/probe/voice.py",str(p),"--synthetic-isolated-host"],
                         cwd=ROOT,capture_output=True,text=True,timeout=120)
    try:
        speech=json.loads(voice.stdout)
        require(isinstance(speech,dict) and speech.get("classification")=="SYNTHETIC","Unexpected speech evidence")
        speech["probe_error"]=voice.returncode!=0 or speech.get("probe_error") is True
        if speech["probe_error"]:speech["exact_expected"]=False
    except (ValueError,RuntimeError,TypeError):
        speech={"classification":"SYNTHETIC","exact_expected":False,"probe_error":True,"failed_stage":"unreadable_probe_result"}
    speech["process_exit"]=voice.returncode
    speech["physical_audio"]="NOT_RUN";speech["network_isolation"]="DOCKER_NETWORK_NONE"
    (OUT/"speech-report.json").write_text(json.dumps(speech,indent=2))
    server=ROOT/"llama.cpp/build/bin/llama-server"
    model=ROOT/"models/Qwen3.5-4B-Q4_K_M.gguf"
    require(server.is_file(),"Built local server missing")
    # Inference server is in the same network-none container, loopback only.
    # No credentials, tools, real data, database or external endpoints.
    env={**os.environ,"PYTHONPATH":"/probe/app","PYTHONNOUSERSITE":"1"}
    report={"classification":"SCOPED_SYNTHETIC_TARI_AUDIO_AND_LOCAL_INFERENCE",
            "model_sha256":digest(model),"llama_binary_sha256":digest(server),
            "whisper_binary_sha256":manifest["whisper_cli"]["sha256"],
            "speech_roundtrip":"PASS" if speech.get("exact_expected") is True else "FAIL",
            "representative_intent_100":"NOT_RUN","application_gateway_selector":"NOT_RUN",
            "physical_audio":"NOT_RUN","network":"none","reasoning_mode":"off",
            "selector_timeout_seconds":5,"release_authorized":False}
    with (OUT/"llm-server-synthetic.log").open("w") as log:
        proc=subprocess.Popen([str(server),"-m",str(model),"--host","127.0.0.1","--port","8088",
                               "-c","2048","-t","2","--parallel","1","--reasoning","off","--reasoning-budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            ready=False;deadline=time.monotonic()+180
            while proc.poll() is None and time.monotonic()<deadline:
                conn=http.client.HTTPConnection("127.0.0.1",8088,timeout=2)
                try:
                    conn.request("GET","/health")
                    response=conn.getresponse()
                    ready=response.status==200
                    response.read(4096)
                except (OSError,http.client.HTTPException):
                    pass
                finally:conn.close()
                if ready:break
                time.sleep(1)
            report["server_ready"]=ready
            if ready:
                # Require actual startup inference, not just a health response.
                # Report startup separately; preserve all original corpus cases.
                startup=subprocess.run([sys.executable,"-c","import json;from lifeline_hospitality.local_model import warm_up;print(json.dumps(warm_up()))"],cwd=ROOT,env=env,capture_output=True,text=True,timeout=35)
                try:
                    startup_report=json.loads(startup.stdout)
                    require(startup.returncode==0 and startup_report["startup_inference"]=="PASS","Startup inference incomplete")
                except (KeyError,ValueError,RuntimeError,TypeError):
                    report["startup_inference"]="FAIL"
                    raise RuntimeError("Startup inference incomplete") from None
                report["startup_inference"]="PASS";report["startup_latency_ms"]=startup_report["latency_ms"]
                (OUT/"startup-inference.json").write_text(json.dumps(startup_report,indent=2))
                benchmark=subprocess.run([sys.executable,"/probe/evaluate.py","--corpus","/probe/intent-corpus.json"],
                                         cwd=ROOT,env=env,capture_output=True,text=True,timeout=1200)
                try:
                    data=json.loads(benchmark.stdout)
                    require(data["classification"]=="SCOPED_TARI_LOCAL_TEXT_INTENT_EVALUATION","Unexpected benchmark identity")
                    require(data["supported_cases"]==100 and data["abstention_cases"]==20,"Unexpected benchmark counts")
                    (OUT/"intent-evaluation.json").write_text(json.dumps(data,indent=2))
                    passed=benchmark.returncode==0 and data["intent_acceptance"] is True and data["raw_model_intent_acceptance"] is True
                    report.update(representative_intent_100="PASS" if passed else "FAIL",
                                  application_gateway_selector="PASS" if data["intent_acceptance"] else "FAIL",
                                  authoritative_data_gateway="NOT_RUN",raw_model_intent_acceptance=data["raw_model_intent_acceptance"],
                                  raw_model_correct_supported=data["raw_model_correct_supported"],raw_model_correct_abstentions=data["raw_model_correct_abstentions"],guard_rejections=data["guard_rejections"],
                                  correct_supported=data["correct_supported"],correct_abstentions=data["correct_abstentions"],
                                  selector_errors=data["selector_errors"],selector_p95_ms=data["selector_p95_ms"])
                except (KeyError,ValueError,RuntimeError,TypeError):
                    report["application_gateway_selector"]="FAIL_UNREADABLE_RESULT"
        finally:
            proc.terminate()
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
            (OUT/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
    require(report["speech_roundtrip"]=="PASS" and report["representative_intent_100"]=="PASS","One or more independent Tari gates failed")

if __name__=="__main__":
    require(os.getuid()!=0,"Non-root only")
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["test"]:test()
    else:raise SystemExit("Unknown stage")
