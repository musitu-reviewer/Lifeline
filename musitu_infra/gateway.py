"""Approved model routing with explicit qualification and bounded failover."""
from __future__ import annotations

from threading import RLock
import time
from typing import Any

import litellm
import math

from .security import Principal

from .observability import PROVIDER_CALLS, PROVIDER_FALLBACKS, audit_event


class ProviderUnavailable(RuntimeError):
    pass


class Gateway:
    """Only preconfigured providers may receive requests; fallback obeys data policy.

    A provider is not routable until it passes explicit canary qualification. Fallback
    targets must be explicitly configured and independently qualified for the same
    data classification. Prompt contents and credentials are never logged here.
    """

    _CONFIG_KEYS = {"model", "api_key", "api_base", "data_classes"}

    def __init__(
        self,
        models: dict[str, dict[str, Any]],
        timeout: float = 30,
        max_tokens: int = 1024,
        fallbacks: dict[str, list[str]] | None = None,
        failure_threshold: int = 2,
        cooldown_seconds: float = 30,
        require_qualification: bool = True,
        require_quality_qualification: bool = True,
    ):
        if not models or not 0 < timeout <= 120 or not 1 <= max_tokens <= 8192:
            raise ValueError("invalid gateway limits")
        if not 1 <= failure_threshold <= 10 or not 1 <= cooldown_seconds <= 600:
            raise ValueError("invalid circuit-breaker limits")
        self.models = {k: dict(v) for k, v in models.items()}
        for alias, cfg in self.models.items():
            if not alias or not isinstance(cfg, dict) or set(cfg) - self._CONFIG_KEYS:
                raise ValueError("invalid provider configuration")
            if not isinstance(cfg.get("model"), str) or not cfg["model"]:
                raise ValueError("model identifier required")
            classes = cfg.get("data_classes", ["public"])
            if not isinstance(classes, list) or not classes or not all(
                x in {"public", "internal", "confidential", "restricted"} for x in classes
            ):
                raise ValueError("invalid provider data-classification policy")
            cfg["data_classes"] = list(dict.fromkeys(classes))
        self.fallbacks = {k: list(v) for k, v in (fallbacks or {}).items()}
        if set(self.fallbacks) - set(self.models):
            raise ValueError("fallback source is not configured")
        for source, targets in self.fallbacks.items():
            if len(targets) != len(set(targets)) or any(
                target not in self.models or target == source for target in targets
            ):
                raise ValueError("invalid fallback target")
        self._validate_acyclic()
        self.timeout, self.max_tokens = timeout, max_tokens
        self.failure_threshold, self.cooldown_seconds = failure_threshold, cooldown_seconds
        self.require_qualification = require_qualification
        self.require_quality_qualification = require_quality_qualification
        self._qualified: set[tuple[str, str]] = set()
        self._quality_qualified: set[tuple[str, str]] = set()
        self._failures = {k: 0 for k in self.models}
        self._open_until = {k: 0.0 for k in self.models}
        self._lock = RLock()

    def _validate_acyclic(self) -> None:
        visiting: set[str] = set()
        visited: set[str] = set()
        def visit(node: str) -> None:
            if node in visiting:
                raise ValueError("fallback routing cycle")
            if node in visited:
                return
            visiting.add(node)
            for child in self.fallbacks.get(node, []):
                visit(child)
            visiting.remove(node)
            visited.add(node)
        for alias in self.models:
            visit(alias)

    @staticmethod
    def _retryable(exc: Exception) -> bool:
        status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
        if status is not None:
            try:
                return int(status) in {408, 409, 425, 429, 500, 502, 503, 504}
            except (TypeError, ValueError):
                return False
        name = type(exc).__name__.lower()
        return any(part in name for part in (
            "timeout", "connection", "ratelimit", "serviceunavailable",
            "internalserver", "temporarilyunavailable",
        ))

    def _breaker_available(self, alias: str) -> bool:
        with self._lock:
            return time.monotonic() >= self._open_until[alias]

    @staticmethod
    def _validate_messages(messages: list[dict]) -> None:
        if not isinstance(messages, list) or not 1 <= len(messages) <= 64:
            raise ValueError("message list must contain between 1 and 64 messages")
        total = 0
        for message in messages:
            if not isinstance(message, dict) or message.get("role") not in {"system", "developer", "user", "assistant"}:
                raise ValueError("invalid chat message")
            content = message.get("content")
            if not isinstance(content, str) or len(content.encode("utf-8")) > 100000:
                raise ValueError("invalid chat message content")
            total += len(content.encode("utf-8"))
        if total > 250000:
            raise ValueError("request payload exceeds the gateway limit")

    def _call(self, alias: str, messages: list[dict], classification: str) -> str:
        self._validate_messages(messages)
        cfg = self.models[alias]
        if classification not in cfg["data_classes"]:
            raise PermissionError("provider is not approved for this data classification")
        if not self._breaker_available(alias):
            raise ProviderUnavailable("provider circuit is open")
        request = {k: v for k, v in cfg.items() if k != "data_classes"}
        try:
            response = litellm.completion(
                **request,
                messages=messages,
                timeout=self.timeout,
                max_tokens=self.max_tokens,
                num_retries=0,
                max_retries=0,
                drop_params=False,
            )
            if not response.choices or response.choices[0].finish_reason not in ("stop", "length"):
                raise RuntimeError("model did not return a text completion")
            value = response.choices[0].message.content
            if not isinstance(value, str) or not value.strip():
                raise RuntimeError("empty model response")
            with self._lock:
                self._failures[alias] = 0
                self._open_until[alias] = 0.0
            PROVIDER_CALLS.labels(alias, "success").inc()
            return value
        except Exception as exc:
            PROVIDER_CALLS.labels(alias, "error").inc()
            if self._retryable(exc):
                with self._lock:
                    self._failures[alias] += 1
                    if self._failures[alias] >= self.failure_threshold:
                        self._open_until[alias] = time.monotonic() + self.cooldown_seconds
            raise

    def qualify(self, alias: str, cases: list[dict], principal: Principal, classification: str) -> dict:
        """Run 2-100 exact/substring canaries against this provider without fallback.

        Cases have {"messages": [...], "expected": "...", "mode": "contains"|"exact"}.
        This establishes contract fitness only; broad reasoning/research benchmarks are
        separate Inspect AI evaluations.
        """
        if not isinstance(principal, Principal):
            raise TypeError("verified Principal required")
        principal.require("models:qualify")
        if classification not in {"public", "internal", "confidential", "restricted"}:
            raise ValueError("invalid data classification")
        if alias not in self.models or not 2 <= len(cases) <= 100:
            raise ValueError("qualification requires a configured provider and 2-100 cases")
        checked = 0
        started = time.monotonic()
        for case in cases:
            if not isinstance(case, dict) or not isinstance(case.get("messages"), list):
                raise ValueError("invalid qualification case")
            expected = case.get("expected")
            mode = case.get("mode", "contains")
            if not isinstance(expected, str) or not expected or mode not in {"contains", "exact"}:
                raise ValueError("invalid qualification assertion")
            actual = self._call(alias, case["messages"], classification)
            ok = actual.strip() == expected if mode == "exact" else expected in actual
            if not ok:
                raise ProviderUnavailable("provider failed a qualification assertion")
            checked += 1
        self._qualified.add((alias, classification))
        return {
            "alias": alias,
            "qualified": True,
            "cases_passed": checked,
            "elapsed_seconds": round(time.monotonic() - started, 4),
            "classification": classification,
            "scope": "canary-contract-only",
        }

    def qualify_quality(self, alias: str, classification: str, report: dict, principal: Principal) -> dict:
        """Authorize a provider only when its same-model Inspect report meets every domain gate."""
        if not isinstance(principal, Principal):
            raise TypeError("verified Principal required")
        principal.require("models:qualify")
        if alias not in self.models or classification not in self.models[alias]["data_classes"]:
            raise PermissionError("provider is not approved for this data classification")
        if (alias, classification) not in self._qualified:
            raise PermissionError("provider canaries must pass before quality qualification")
        if (
            not isinstance(report, dict)
            or report.get("benchmark_suite") != "MUSITU synthetic Inspect AI v1"
            or report.get("model") != self.models[alias]["model"]
        ):
            raise ValueError("benchmark report suite/model does not match the configured provider")
        domains = report.get("domains")
        thresholds = {
            "reasoning_benchmark": (0.80, 3),
            "research_grounding_benchmark": (0.80, 3),
            "mathematical_reasoning_benchmark": (0.80, 3),
            "tool_use_benchmark": (0.80, 2),
        }
        measured = {}
        qualified = isinstance(domains, dict)
        for name, (minimum, minimum_samples) in thresholds.items():
            item = domains.get(name, {}) if isinstance(domains, dict) else {}
            try:
                accuracy = float(item.get("accuracy"))
                total = int(item.get("total"))
            except (TypeError, ValueError):
                accuracy, total = 0.0, 0
            passed = item.get("status") == "success" and math.isfinite(accuracy) and total >= minimum_samples and accuracy >= minimum
            measured[name] = {"accuracy": accuracy, "total": total, "minimum_accuracy": minimum, "qualified": passed}
            qualified = qualified and passed
        key = (alias, classification)
        if qualified:
            self._quality_qualified.add(key)
        else:
            self._quality_qualified.discard(key)
        return {"alias": alias, "classification": classification, "qualified": qualified, "domains": measured}
    def complete(
        self,
        alias: str,
        messages: list[dict],
        principal: Principal,
        classification: str,
    ) -> str:
        if not isinstance(principal, Principal):
            raise TypeError("verified Principal required")
        principal.require("models:invoke")
        if classification not in {"public", "internal", "confidential", "restricted"}:
            raise ValueError("invalid data classification")
        if alias not in self.models:
            raise ValueError("unapproved model")
        configured_route = [alias] + self.fallbacks.get(alias, [])
        allowed_route = [
            candidate for candidate in configured_route
            if classification in self.models[candidate]["data_classes"]
        ]
        if not allowed_route:
            raise PermissionError("no configured provider is approved for this data classification")
        route = [
            candidate for candidate in allowed_route
            if (not self.require_qualification or (candidate, classification) in self._qualified)
            and (not self.require_quality_qualification or (candidate, classification) in self._quality_qualified)
        ]
        if not route:
            raise ProviderUnavailable("no provider has passed qualification for this data classification")
        errors: list[Exception] = []
        previous = alias
        for candidate in route:
            if self.require_qualification and (candidate, classification) not in self._qualified:
                continue
            if classification not in self.models[candidate]["data_classes"]:
                continue
            try:
                if candidate != alias:
                    PROVIDER_FALLBACKS.labels(previous, candidate).inc()
                    audit_event("model.provider.fallback", principal, from_alias=previous,
                                to_alias=candidate, classification=classification)
                value = self._call(candidate, messages, classification)
                audit_event("model.provider.succeeded", principal, provider_alias=candidate,
                            classification=classification)
                return value
            except PermissionError:
                raise
            except Exception as exc:
                errors.append(exc)
                audit_event("model.provider.failed", principal, provider_alias=candidate,
                            classification=classification, retryable=self._retryable(exc))
                if not self._retryable(exc) and not isinstance(exc, ProviderUnavailable):
                    raise
                previous = candidate
        if errors:
            raise ProviderUnavailable("all approved providers failed or were unavailable") from errors[-1]
        raise ProviderUnavailable("no qualified provider is approved for this data classification")
