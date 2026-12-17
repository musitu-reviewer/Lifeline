"""Actual native local-model speech qualification, invoked only by the guarded synthetic gateway."""
import os
import pathlib
import socket
import time
from voice_input import run_corpus,norm,PHRASES
from voice_output import model_readback,synthesize

def require(ok,msg):
    if not ok: raise ValueError(msg)

def qualify(tari,root):
    require(os.getuid()!=0 and os.getgid()!=0,'Restricted native user required')
    require(sorted(n for _,n in socket.if_nameindex())==['lo'],'Loopback-only execution required')
    require(pathlib.Path(root)==pathlib.Path('/opt/lifeline-voice'),'Scanned voice payload path required')
    start=time.monotonic()
    fresh=run_corpus(root)
    require(fresh['exact_matches']==16 and fresh['silence_text'].strip() in ('','[BLANK_AUDIO]'),'Fresh audio corpus incomplete')
    oracle={norm(p):None for p in PHRASES}
    oracle[norm(PHRASES[0])]=('rooms.list_available',['TEST-01'])
    oracle[norm(PHRASES[1])]=('stays.list_due',['TEST-02'])
    records=[];seen=set()
    for row in fresh['records']:
        phrase=norm(row['expected']);key=(row['voice'],phrase)
        require(phrase in oracle and row['voice'] in ('en','en-us') and key not in seen and row['exact_match'] is True and norm(row['actual'])==phrase,'Unexpected speech corpus')
        seen.add(key)
        t=time.monotonic()
        result=tari.interpret(row['actual'])
        latency=round((time.monotonic()-t)*1000,3)
        adapted=model_readback(result)
        if oracle[phrase] is None:
            require(result.get('status')=='ABSTAIN','Unsupported speech admitted')
        else:
            tool,rooms=oracle[phrase]
            require(result.get('tool')==tool and result.get('rooms')==rooms,'Authoritative speech readback differs')
        spoken=synthesize(adapted,root)
        records.append({'voice':row['voice'],'input_phrase':phrase,'model_readback_latency_ms':latency,'result':result.get('tool','ABSTAIN'),**spoken})
    require(len(seen)==16,'Incomplete actual model corpus')
    return {'classification':'SCOPED_NATIVE_MODEL_SPEECH_NOT_RELEASE','actual_model_gateway':'tari.interpret','input_exact_matches':fresh['exact_matches'],'output_exact_matches':sum(r['output_exact_match'] is True for r in records),'read_admissions':sum(r['result']!='ABSTAIN' for r in records),'unsupported_abstentions':sum(r['result']=='ABSTAIN' for r in records),'silence_abstention':True,'network_interfaces':['lo'],'elapsed_ms':round((time.monotonic()-start)*1000,3),'records':records,'fresh_asr_evidence':fresh,'physical_audio':'NOT_RUN','release_authorized':False}
