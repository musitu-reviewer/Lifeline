import pytest

from musitu_infra.private_runtime import PrivateRuntimeBridge
from tests.auth_helpers import make_test_principal


class StubPrivateRuntime:
    def capabilities(self):
        return {"memory.read", "reasoning.invoke"}

    def invoke(self, operation, payload, context):
        return {"operation": operation, "payload": payload, "tenant": context["tenant_id"]}


def test_private_runtime_bridge_scopes_and_binds_tenant():
    bridge = PrivateRuntimeBridge(StubPrivateRuntime())
    principal = make_test_principal("tenant-a", {"memory:read"})
    result = bridge.invoke(principal, "memory.read", {"query": "synthetic"})
    assert result["tenant"] == "tenant-a"
    assert result["payload"] == {"query": "synthetic"}
    with pytest.raises(PermissionError):
        bridge.invoke(principal, "reasoning.invoke", {"question": "test"})


def test_private_runtime_bridge_refuses_tenant_override_and_unknown_actions():
    bridge = PrivateRuntimeBridge(StubPrivateRuntime())
    principal = make_test_principal("tenant-a", {"memory:read", "tools:execute"})
    with pytest.raises(ValueError):
        bridge.invoke(principal, "memory.read", {"tenant_id": "tenant-b"})
    with pytest.raises(ValueError):
        bridge.invoke(principal, "memory.read", {"meta": {"tenant_id": "tenant-b"}})
    with pytest.raises(PermissionError):
        bridge.invoke(principal, "tools.execute", {"operation": "shell"})
