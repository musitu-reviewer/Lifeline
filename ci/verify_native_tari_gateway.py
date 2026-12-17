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

def check_speech(native,payload):
    """Independently bind all speech observations to the executable bytes."""
    from voice_input import MODEL_SHA256,PHRASES,norm
    from voice_output import output_matches
    speech=native.get('speech',{})
    require(speech.get('classification')=='SCOPED_NATIVE_MODEL_SPEECH_NOT_RELEASE' and speech.get('actual_model_gateway')=='tari.interpret' and speech.get('network_interfaces')==['lo'] and speech.get('physical_audio')=='NOT_RUN' and speech.get('release_authorized') is False,'Native model speech missing')
    require(speech.get('input_exact_matches')==speech.get('output_exact_matches')==16 and speech.get('read_admissions')==4 and speech.get('unsupported_abstentions')==12 and speech.get('silence_abstention') is True,'Native model speech acceptance incomplete')
    hashes={p:h for h,p in (line.split() for line in payload.splitlines())}
    require(set(hashes)=={'/opt/lifeline-voice/whisper-cli','/opt/lifeline-voice/small.en.bin','/usr/bin/espeak-ng','/usr/bin/ffmpeg'} and all(re.fullmatch(r'[0-9a-f]{64}',h) for h in hashes.values()) and hashes['/opt/lifeline-voice/small.en.bin']==MODEL_SHA256,'Speech payload identity differs')
    fresh=speech['fresh_asr_evidence']
    keys={(voice,norm(p)) for voice in ('en','en-us') for p in PHRASES}
    require(fresh['exact_matches']==16 and fresh['model_sha256']==MODEL_SHA256 and fresh['engine_sha256']==hashes['/opt/lifeline-voice/whisper-cli'] and fresh['silence_text'].strip() in ('','[BLANK_AUDIO]'),'Fresh speech payload differs')
    require(len(fresh['records'])==16 and {(r['voice'],norm(r['expected'])) for r in fresh['records']}==keys and all(r['exact_match'] is True and norm(r['actual'])==norm(r['expected']) and re.fullmatch(r'[0-9a-f]{64}',r['audio_sha256']) for r in fresh['records']),'Fresh audio evidence incomplete')
    records=speech['records']
    require(len(records)==16 and {(r['voice'],r['input_phrase']) for r in records}==keys,'Spoken corpus identity differs')
    for r in records:
        expected,tool={
            norm(PHRASES[0]):('Room test zero one is available.','rooms.list_available'),
            norm(PHRASES[1]):('The stay in room test zero two is past the scheduled end time.','stays.list_due')
        }.get(r['input_phrase'],('I cannot answer that request.','ABSTAIN'))
        require(r['result']==tool and r['text']==expected and r['output_exact_match'] is True and output_matches(r['output_transcript'],expected),'Spoken authoritative meaning differs')
        require(r['output_asr_model_sha256']==MODEL_SHA256 and r['output_asr_engine_sha256']==hashes['/opt/lifeline-voice/whisper-cli'] and r['engine_sha256']==hashes['/usr/bin/espeak-ng'] and all(re.fullmatch(r'[0-9a-f]{64}',r[k]) for k in ('audio_sha256','output_pcm_sha256')),'Spoken payload digest differs')
        require(type(r['model_readback_latency_ms']) in (int,float) and math.isfinite(r['model_readback_latency_ms']) and 0<=r['model_readback_latency_ms']<=5000,'Model speech latency exceeds limit')
    return speech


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
