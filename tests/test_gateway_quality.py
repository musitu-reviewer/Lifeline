from types import SimpleNamespace
import pytest

from musitu_infra.gateway import Gateway, ProviderUnavailable
from tests.auth_helpers import make_test_principal


def _response(value):
    return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=value))])


def _canaries():
    return [
        {"messages":[{"role":"user","content":"canary one"}],"expected":"CANARY_OK","mode":"exact"},
        {"messages":[{"role":"user","content":"canary two"}],"expected":"CANARY_OK","mode":"exact"},
    ]


def _report(model, accuracy):
    return {"benchmark_suite":"MUSITU synthetic Inspect AI v1", "model": model, "domains": {
        "reasoning_benchmark":{"status":"success","accuracy":accuracy,"total":3},
        "research_grounding_benchmark":{"status":"success","accuracy":1.0,"total":3},
        "mathematical_reasoning_benchmark":{"status":"success","accuracy":1.0,"total":3},
        "tool_use_benchmark":{"status":"success","accuracy":1.0,"total":2},
    }}


def test_quality_report_gate_must_pass_after_canaries(monkeypatch):
    monkeypatch.setattr("musitu_infra.gateway.litellm.completion", lambda **kwargs: _response("CANARY_OK"))
    gateway = Gateway({"provider":{"model":"openai/qualified-model","data_classes":["public"]}})
    principal = make_test_principal("quality-operator")
    gateway.qualify("provider", _canaries(), principal, "public")
    messages = [{"role":"user","content":"hello"}]
    with pytest.raises(ProviderUnavailable):
        gateway.complete("provider", messages, principal, "public")
    weak = gateway.qualify_quality("provider", "public", _report("openai/qualified-model", 0.5), principal)
    assert weak["qualified"] is False
    with pytest.raises(ProviderUnavailable):
        gateway.complete("provider", messages, principal, "public")
    strong = gateway.qualify_quality("provider", "public", _report("openai/qualified-model", 1.0), principal)
    assert strong["qualified"] is True
    assert gateway.complete("provider", messages, principal, "public") == "CANARY_OK"


def test_quality_report_cannot_be_replayed_for_another_model(monkeypatch):
    monkeypatch.setattr("musitu_infra.gateway.litellm.completion", lambda **kwargs: _response("CANARY_OK"))
    gateway = Gateway({"provider":{"model":"provider/real-model"}})
    principal = make_test_principal("quality-operator")
    gateway.qualify("provider", _canaries(), principal, "public")
    with pytest.raises(ValueError):
        gateway.qualify_quality("provider", "public", _report("provider/different-model", 1.0), principal)
