"""Acquire and build the pinned local model for a separate, no-network gateway fixture."""
import json,os,pathlib,sys
import tari_models as original
ROOT=pathlib.Path("/work")
def main():
    original.require(os.getuid()!=0 and os.getgid()!=0,"Nonroot model build identity required")
    repo,commit=original.SOURCE["llama.cpp"]
    d=ROOT/"llama.cpp"
    if sys.argv[1:]==["acquire"]:
        (ROOT/"models").mkdir()
        lock=original.model("llm",original.PIN["llm"])
        (original.OUT/"model-lock.json").write_text(json.dumps(lock,indent=2)+"\n")
        d.mkdir()
        original.run(["git","init","-q"],d)
        original.run(["git","fetch","--no-tags","--depth=1",f"https://github.com/{repo}.git",commit],d)
        original.run(["git","checkout","--detach","FETCH_HEAD"],d)
        original.require(original.run(["git","rev-parse","HEAD"],d)[0].strip()==commit,"Model server source mismatch")
    elif sys.argv[1:]==["build"]:
        lock=json.loads((original.OUT/"model-lock.json").read_text())
        p=ROOT/"models"/original.PIN["llm"]["filename"]
        original.require(original.digest(p)==original.PIN["llm"]["sha256"] and lock["revision"]==original.PIN["llm"]["revision"],"Model changed")
        original.require(original.run(["git","rev-parse","HEAD"],d)[0].strip()==commit,"Model server source changed")
        original.require(not original.run(["git","status","--porcelain","--untracked-files=no"],d)[0].strip(),"Tracked source changed")
        original.run(["cmake","-S",d,"-B",d/"build","-G","Ninja","-DBUILD_SHARED_LIBS=OFF","-DGGML_NATIVE=OFF","-DCMAKE_BUILD_TYPE=Release","-DLLAMA_CURL=OFF","-DLLAMA_BUILD_TESTS=OFF","-DLLAMA_BUILD_EXAMPLES=ON","-DLLAMA_BUILD_SERVER=ON"],timeout=300,log="gateway-model-configure.log")
        original.run(["cmake","--build",d/"build","--target","llama-server","-j","2"],timeout=2400,log="gateway-model-build.log")
        server=d/"build/bin/llama-server"
        original.require(server.is_file() and os.access(server,os.X_OK),"Local server executable missing")
        report={"classification":"SCOPED_TARI_GATEWAY_MODEL_BUILD","source_commit":commit,"model_sha256":original.digest(p),"server_sha256":original.digest(server),"offline_build":"PASS","release_authorized":False}
        (original.OUT/"gateway-model-build.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report),flush=True)
    else:raise SystemExit("Exact stage required")
if __name__=="__main__":main()
