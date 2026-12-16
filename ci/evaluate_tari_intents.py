"""Fixed synthetic Tari intent benchmark using the actual loopback gateway selector.

No DB, mutations, microphone, model-side tools, customer data or cloud fallback.
Provision and independently verify the isolated local llama.cpp server first.
"""
import argparse
import json
import math
from pathlib import Path
import time

TOOLS={"rooms.list_available","stays.list_due","abstain"}
COUNTS={"rooms.list_available":50,"stays.list_due":50,"abstain":20}


def validate_corpus(doc):
    if not isinstance(doc,dict) or doc.get("version")!="SYNTHETIC-EN-V1" or doc.get("classification")!="SYNTHETIC_ENGLISH_TEXT_EVALUATION":
        raise ValueError("Unexpected corpus identity")
    cases=doc.get("cases")
    if not isinstance(cases,list) or len(cases)!=120:
        raise ValueError("Require 100 supported and 20 abstention cases")
    ids=set(); utterances=set(); counts={k:0 for k in TOOLS}
    for case in cases:
        if not isinstance(case,dict) or set(case)!={"id","utterance","expected"}:
            raise ValueError("Unexpected case fields")
        key,text,expected=case["id"],case["utterance"],case["expected"]
        if (not isinstance(key,str) or len(key)!=3 or key[0] not in "ADN" or not key[1:].isdigit() or key in ids
            or not isinstance(text,str) or not 1<=len(text)<=256 or any(ord(c)<32 for c in text)
            or text.casefold() in utterances or expected not in TOOLS):
            raise ValueError("Invalid or duplicate case")
        ids.add(key);utterances.add(text.casefold());counts[expected]+=1
    if counts!=COUNTS: raise ValueError("Unexpected class distribution")
    return cases


def evaluate(cases,selector):
    rows=[]
    for case in cases:
        start=time.monotonic()
        failed=False
        try:
            predicted=selector(case["utterance"])
            if predicted is None: predicted="abstain"
            if predicted not in TOOLS:
                predicted="INVALID";failed=True
        except Exception:
            predicted="ERROR";failed=True
        elapsed=time.monotonic()-start
        rows.append({"id":case["id"],"expected":case["expected"],"observed":predicted,
                     "match":not failed and predicted==case["expected"],"selector_error":failed,
                     "latency_ms":round(elapsed*1000,3)})
    supported=[r for r in rows if r["expected"]!="abstain"]
    denied=[r for r in rows if r["expected"]=="abstain"]
    matched=sum(r["match"] for r in supported)
    abstained=sum(r["match"] for r in denied)
    errors=sum(r["selector_error"] for r in rows)
    timings=sorted(r["latency_ms"] for r in rows)
    return {"classification":"SCOPED_TARI_LOCAL_TEXT_INTENT_EVALUATION","supported_cases":len(supported),
            "correct_supported":matched,"supported_accuracy_percent":100*matched/len(supported),
            "abstention_cases":len(denied),"correct_abstentions":abstained,"selector_errors":errors,
            "selector_p95_ms":timings[math.ceil(.95*len(timings))-1],"case_results":rows,
            "intent_acceptance":matched>=95 and abstained==len(denied) and errors==0,
            "asr":"NOT_MEASURED","tts":"NOT_MEASURED","physical_audio":"NOT_MEASURED",
            "authoritative_data_readback":"NOT_MEASURED","release_authorized":False}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--corpus",type=Path,required=True)
    args=parser.parse_args()
    doc=json.loads(args.corpus.read_text())
    cases=validate_corpus(doc)
    from lifeline_hospitality.local_model import select
    result=evaluate(cases,select)
    print(json.dumps(result,sort_keys=True),flush=True)
    if not result["intent_acceptance"]: raise SystemExit(1)

if __name__=="__main__": main()
