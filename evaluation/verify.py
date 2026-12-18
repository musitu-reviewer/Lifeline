from inspect_ai.log import list_eval_logs, read_eval_log
logs=list_eval_logs("evidence/inspect")
assert logs, "no Inspect logs"
for info in logs:
    log=read_eval_log(info)
    assert log.status=="success", log.status
    assert log.samples and len(log.samples)==2
    for sample in log.samples:
        assert sample.scores and all(score.value=="C" for score in sample.scores.values()),sample.id
print("Inspect AI numerical contract: all samples correct (synthetic; no frontier claim)")
