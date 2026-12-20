"""Private-package integration seam. Proprietary implementation stays in a private artifact."""
from __future__ import annotations

from importlib.metadata import entry_points
import json
from typing import Any, Protocol, runtime_checkable

from .observability import current_trace_id
from .security import Principal


_OPERATION_SCOPES = {
    "memory.read": "memory:read",
    "memory.write": "memory:write",
    "reasoning.invoke": "orchestration:invoke",
    "research.invoke": "research:invoke",
    "tools.execute": "tools:execute",
    "specialists.route": "specialists:invoke",
    "learning.update": "learning:write",
    "voice.process": "voice:invoke",
    "multimodal.process": "multimodal:invoke",
}


@runtime_checkable
class PrivateIntelligenceRuntime(Protocol):
    """Implemented by the privately distributed MUSITU runtime package."""

    def capabilities(self) -> set[str]:
        ...

    def invoke(
        self,
        operation: str,
        payload: dict[str, Any],
        context: dict[str, str],
    ) -> Any:
        ...


class PrivateRuntimeUnavailable(RuntimeError):
    pass


def _contains_tenant_override(value: Any) -> bool:
    if isinstance(value, dict):
        if any(str(key).lower() in {"tenant", "tenant_id", "tenantid"} for key in value):
            return True
        return any(_contains_tenant_override(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_contains_tenant_override(item) for item in value)
    return False


class PrivateRuntimeBridge:
    """Authorize every call before delegating to the confidential implementation."""

    def __init__(self, runtime: PrivateIntelligenceRuntime):
        if not isinstance(runtime, PrivateIntelligenceRuntime):
            raise TypeError("private runtime does not implement the required interface")
        capabilities = runtime.capabilities()
        if not isinstance(capabilities, set) or not capabilities.issubset(_OPERATION_SCOPES):
            raise ValueError("private runtime advertised unknown capabilities")
        self.runtime = runtime
        self._capabilities = frozenset(capabilities)

    @property
    def capabilities(self) -> frozenset[str]:
        return self._capabilities

    def invoke(self, principal: Principal, operation: str, payload: dict[str, Any]) -> Any:
        if not isinstance(principal, Principal):
            raise TypeError("verified Principal required")
        required_scope = _OPERATION_SCOPES.get(operation)
        if required_scope is None or operation not in self._capabilities:
            raise PermissionError("operation is not registered in the private runtime")
        principal.require(required_scope)
        if not isinstance(payload, dict) or _contains_tenant_override(payload):
            raise ValueError("payload must be an object and cannot override tenant identity")
        # Validate serializability/size before crossing the private plugin boundary.
        encoded = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode("utf-8")
        if len(encoded) > 1_000_000:
            raise ValueError("private runtime payload exceeds the configured limit")
        context = {
            "tenant_id": principal.tenant_id,
            "subject": principal.subject,
            "trace_id": current_trace_id(),
        }
        return self.runtime.invoke(operation, payload, context)


def load_private_runtime() -> PrivateRuntimeBridge:
    """Load exactly one entry point from the private runtime distribution.

    The public repository intentionally contains only this contract. Install the
    proprietary package in the private deployment image; do not commit its source,
    weights, prompts, datasets or credentials to the public integration repository.
    """
    candidates = list(entry_points(group="musitu.private_runtime"))
    if len(candidates) != 1:
        raise PrivateRuntimeUnavailable(
            "expected exactly one installed musitu.private_runtime entry point"
        )
    factory = candidates[0].load()
    runtime = factory()
    return PrivateRuntimeBridge(runtime)
