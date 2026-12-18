from inspect_ai.log import list_eval_logs, read_eval_log
logs=list_eval_logs("evidence/provider")
assert logs, "no provider evaluation logs"
for info in logs:
    log=read_eval_log(info)
    assert log.status=="success",log.status
    assert log.samples and len(log.samples)==3
    scores=[]
    for sample in log.samples:
        assert sample.scores, "missing score"
        scores.extend(score.value for score in sample.scores.values())
    print("REAL_LOCAL_MODEL_SYNTHETIC_SCORE",sum(v=="C" for v in scores),"/",len(scores))
print("Provider transport and generation verified; no frontier qualification")
