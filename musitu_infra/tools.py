import json, subprocess, time, uuid
from threading import Event

class ToolRunner:
    """Fixed pure operations only, in a dedicated network-disabled Docker container."""
    def __init__(self,image="musitu-tool-worker:dev"):
        self.image=image
    def run(self,operation,payload,timeout=5,cancel: Event|None=None):
        if operation not in {"sum","delay"} or not 0<timeout<=60:
            raise ValueError("unregistered tool or timeout")
        raw=json.dumps({"op":operation,"payload":payload},allow_nan=False)
        if len(raw.encode())>65536: raise ValueError("tool input too large")
        name="musitu-tool-"+uuid.uuid4().hex
        cmd=["docker","run","--pull=never","--rm","-i","--name",name,"--network","none",
             "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","32",
             "--memory","128m","--memory-swap","128m","--cpus","0.5","--user","65534:65534",
             self.image]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        deadline=time.monotonic()+timeout
        try:
            initial=raw
            while True:
                if cancel is not None and cancel.is_set(): raise InterruptedError("tool cancelled")
                remaining=deadline-time.monotonic()
                if remaining<=0: raise TimeoutError("tool exceeded deadline")
                try:
                    out,err=proc.communicate(input=initial,timeout=min(remaining,0.1))
                    break
                except subprocess.TimeoutExpired:
                    initial=None
            if proc.returncode: raise RuntimeError("isolated tool failed")
            return json.loads(out)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
            subprocess.run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,check=False)
