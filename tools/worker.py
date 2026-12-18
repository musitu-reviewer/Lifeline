import json, math, sys, time
request=json.loads(sys.stdin.read(65537))
op,payload=request["op"],request["payload"]
if op=="sum":
    if not isinstance(payload,list) or len(payload)>10000 or any(type(x) not in (int,float) or not math.isfinite(x) for x in payload):
        raise ValueError("invalid numeric list")
    result=math.fsum(payload)
elif op=="delay":
    if type(payload) not in (int,float) or not 0<=payload<=60: raise ValueError("invalid delay")
    time.sleep(payload)
    result="done"
else:
    raise ValueError("unknown operation")
print(json.dumps({"result":result},allow_nan=False))
