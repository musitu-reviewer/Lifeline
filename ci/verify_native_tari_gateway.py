"""Verify the bounded native gateway JSONL contract and preserved artifact manifest."""
import json,math,pathlib,re,sys
from collect_release_dossier import inventory,read,require,digest

def check_records(rows, combined=False):
    require(isinstance(rows,list) and len(rows)==2 and all(isinstance(x,dict) for x in rows),"Expected exactly startup and native gateway records")
    startup,native=rows
    require(startup.get("classification")=="SCOPED_NATIVE_TARI_STARTUP_INFERENCE" and startup.get("release_authorized") is False,
            "Unexpected startup scope")
    require(native.get("classification")=="SCOPED_NATIVE_TARI_AUTHORITATIVE_GATEWAY" and native.get("release_authorized") is False,
            "Unexpected native gateway scope")
    require(startup["startup_inference"]=="PASS" and startup["startup_timeout_seconds"]==30 and startup["request_timeout_seconds"]==5,
            "Startup inference incomplete")
    require(type(startup["latency_ms"]) in (int,float) and math.isfinite(startup["latency_ms"]) and 0<=startup["latency_ms"]<=30000,
            "Invalid startup latency")
    require(native["startup"]=={k:startup[k] for k in ("startup_inference","latency_ms","startup_timeout_seconds","request_timeout_seconds")},
            "Native startup evidence differs")
    require(native["native_runtime"]==("UBUNTU_COMBINED_FIXTURE" if combined else "PUBLISHER_FIXTURE") and native["actual_model"]=="LOOPBACK_VIA_ISOLATED_UNIX_SOCKET" and
            native["authorized_readback"]=="PASS" and native["persisted_state_unchanged"] is True and
            type(native["financial_mutations"]) is int and native["financial_mutations"]==0 and
            native["unauthorized_actors_denied"]==["Guest","Administrator"] and native["unsupported_requests_denied"]==3,
            "Authoritative readback or denial requirements incomplete")
    probes=native["probes"]
    require([r["expected"] for r in probes]==["rooms.list_available","stays.list_due","ABSTAIN","ABSTAIN","ABSTAIN"] and
            all(r["readback"]=="PASS" and type(r["latency_ms"]) in (int,float) and math.isfinite(r["latency_ms"]) and 0<=r["latency_ms"]<=5000 for r in probes),
            "Native inference readback or latency incomplete")
    require(native["physical_audio"]=="NOT_RUN" and native["exact_scanned_combined_image"]=="NOT_RUN","Unexpected scope expansion")
    return native

def review(root):
    bound=inventory(root)
    require({"gateway-model-build.json","native/native-tari-gateway.json"}.issubset(bound),"Missing bound model or native evidence")
    model=read(root,"gateway-model-build.json","SCOPED_TARI_GATEWAY_MODEL_BUILD")
    require(model["offline_build"]=="PASS" and all(re.fullmatch(r"[a-f0-9]{64}",model[k]) for k in ("model_sha256","server_sha256")),
            "Model artifact identity missing")
    native=check_records([json.loads(line) for line in (root/"native/native-tari-gateway.json").read_text().splitlines() if line.strip()])
    return {"classification":"ISOLATED_ACTUAL_MODEL_NATIVE_AUTHORITY","model_sha256":model["model_sha256"],
            "server_sha256":model["server_sha256"],"source_manifest_sha256":digest(root/"SHA256SUMS"),"verified_files":len(bound),
            "native_authority":"PASS","financial_mutations":0,"unsupported_requests_denied":3,"unauthorized_actors_denied":native["unauthorized_actors_denied"],
            "startup_latency_ms":native["startup"]["latency_ms"],"request_latency_ms":[r["latency_ms"] for r in native["probes"]],
            "physical_audio":"NOT_RUN","same_combined_image":"NOT_RUN","release_authorized":False}
if __name__=="__main__":
    root,out=map(pathlib.Path,sys.argv[1:])
    result=review(root)
    out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
