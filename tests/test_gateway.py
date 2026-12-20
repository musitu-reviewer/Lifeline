from types import SimpleNamespace
import pytest

from musitu_infra.gateway import Gateway, ProviderUnavailable


class ProviderError(Exception):
    status_code = 503


def _response(value):
    return SimpleNamespace(choices=[SimpleNamespace(
        finish_reason="stop",
        message=SimpleNamespace(content=value),
    )])


def _canaries():
    return [
        {"messages":[{"role":"user","content":"canary one"}],"expected":"CANARY_OK","mode":"exact"},
        {"messages":[{"role":"user","content":"canary two"}],"expected":"CANARY_OK","mode":"exact"},
    ]


def test_provider_qualification_and_classification(monkeypatch):
    calls = []
    def fake_completion(**kwargs):
        calls.append(kwargs["model"])
        return _response("CANARY_OK")
    monkeypatch.setattr("musitu_infra.gateway.litellm.completion", fake_completion)
    gateway = Gateway({
        "public-only":{"model":"provider/public","data_classes":["public"]},
        "confidential":{"model":"provider/private","data_classes":["public","confidential"]},
    })
    with pytest.raises(PermissionError):
        gateway.complete("public-only",[{"role":"user","content":"private"}],"confidential")
    gateway.qualify("confidential",_canaries(),"confidential")
    assert gateway.complete("confidential",[{"role":"user","content":"safe"}],"confidential")=="CANARY_OK"
    assert calls == ["provider/private","provider/private","provider/private"]


def test_classification_specific_qualification_required(monkeypatch):
    monkeypatch.setattr("musitu_infra.gateway.litellm.completion",lambda **kwargs:_response("CANARY_OK"))
    gateway=Gateway({"only-public":{"model":"provider/public","data_classes":["public"]}})
    gateway.qualify("only-public",_canaries(),"public")
    with pytest.raises(ProviderUnavailable):
        gateway.complete("only-public",[{"role":"user","content":"sensitive"}],"confidential")


def test_fallback_occurs_only_for_transient_provider_failure(monkeypatch):
    state={"primary_fails":False}
    def fake_completion(**kwargs):
        if kwargs["model"]=="provider/primary" and state["primary_fails"]:
            raise ProviderError("transient failure")
        return _response("CANARY_OK")
    monkeypatch.setattr("musitu_infra.gateway.litellm.completion",fake_completion)
    gateway=Gateway(
        {"primary":{"model":"provider/primary","data_classes":["public"]},
         "backup":{"model":"provider/backup","data_classes":["public"]}},
        fallbacks={"primary":["backup"]},
        failure_threshold=1,
        cooldown_seconds=10,
    )
    gateway.qualify("primary",_canaries())
    gateway.qualify("backup",_canaries())
    state["primary_fails"]=True
    assert gateway.complete("primary",[{"role":"user","content":"hello"}])=="CANARY_OK"
    assert gateway._open_until["primary"]>0


def test_fallback_cycle_is_rejected():
    with pytest.raises(ValueError):
        Gateway(
            {"a":{"model":"provider/a"},"b":{"model":"provider/b"}},
            fallbacks={"a":["b"],"b":["a"]},
        )
