"""Low-cardinality observability with correlation IDs and no prompt/secret logging."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import re
import time
import uuid

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from .security import Principal

logger = logging.getLogger("musitu.audit")
_SAFE_LABEL = re.compile(r"^[a-z][a-z0-9_.:-]{0,63}$")
_trace_id: ContextVar[str] = ContextVar("musitu_trace_id", default="")

REQUESTS = Counter(
    "musitu_requests_total",
    "MUSITU service requests",
    ("component", "operation", "outcome"),
)
LATENCY = Histogram(
    "musitu_request_duration_seconds",
    "MUSITU service request duration",
    ("component", "operation"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
PROVIDER_CALLS = Counter(
    "musitu_provider_calls_total",
    "Model provider calls",
    ("provider_alias", "outcome"),
)
PROVIDER_FALLBACKS = Counter(
    "musitu_provider_fallbacks_total",
    "Model provider fallback attempts",
    ("from_alias", "to_alias"),
)


def current_trace_id() -> str:
    return _trace_id.get()


def _emit(event: str, principal: Principal | None, **attributes: object) -> None:
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "trace_id": current_trace_id() or None,
        "tenant_fingerprint": principal.tenant_fingerprint if principal else None,
        **attributes,
    }
    logger.info(json.dumps(record, sort_keys=True, separators=(",", ":"), default=str))


@contextmanager
def request_span(component: str, operation: str, principal: Principal):
    """Record duration/outcome; never accepts or emits request bodies."""
    if not _SAFE_LABEL.fullmatch(component) or not _SAFE_LABEL.fullmatch(operation):
        raise ValueError("observability labels must be bounded static identifiers")
    trace = uuid.uuid4().hex
    token = _trace_id.set(trace)
    started = time.monotonic()
    outcome = "success"
    try:
        _emit("request.started", principal, component=component, operation=operation)
        yield trace
    except BaseException:
        outcome = "error"
        raise
    finally:
        elapsed = time.monotonic() - started
        REQUESTS.labels(component, operation, outcome).inc()
        LATENCY.labels(component, operation).observe(elapsed)
        _emit("request.finished", principal, component=component, operation=operation,
              outcome=outcome, duration_seconds=round(elapsed, 6))
        _trace_id.reset(token)


def audit_event(event: str, principal: Principal, **attributes: object) -> None:
    sensitive_markers = ("prompt", "message", "content", "token", "secret", "password", "tenant", "authorization", "api_key", "document", "query")
    if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,95}", event or "") or any(any(marker in key.lower() for marker in sensitive_markers) for key in attributes):
        raise ValueError("sensitive audit attributes are not permitted")
    _emit(event, principal, **attributes)


def metrics_payload(principal: Principal) -> tuple[bytes, str]:
    """Return Prometheus exposition only to explicitly authorized operators."""
    if not isinstance(principal, Principal):
        raise TypeError("verified Principal required")
    principal.require("observability:read")
    return generate_latest(), CONTENT_TYPE_LATEST
