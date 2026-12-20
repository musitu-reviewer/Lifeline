import os
import psycopg
import pytest

from musitu_infra.security import AuthorizationError, AuthenticationError, JWTAuthenticator
from musitu_infra.persistence import Store
from musitu_infra.orchestration import thread_config
from tests.auth_helpers import make_test_principal, _AUTH
from musitu_infra.observability import metrics_payload, audit_event, request_span


def test_verified_principal_contains_tenant_and_scopes():
    principal = make_test_principal("tenant-alpha", {"memory:read", "orchestration:invoke"})
    assert principal.tenant_id == "tenant-alpha"
    assert principal.tenant_fingerprint != principal.tenant_id
    principal.require("memory:read")
    with pytest.raises(AuthorizationError):
        principal.require("memory:write")


def test_untrusted_tenant_string_is_rejected():
    with pytest.raises(TypeError):
        Store("postgresql://unused", "tenant-alpha")


def test_orchestration_thread_id_requires_permission():
    principal = make_test_principal("tenant-alpha", {"memory:read"})
    with pytest.raises(AuthorizationError):
        thread_config(principal, "session-1")


def test_tampered_token_is_rejected():
    principal = make_test_principal("tenant-alpha")
    # Recreate a valid-looking token with a damaged signature segment.
    import jwt
    from tests.auth_helpers import _PRIVATE
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"iss":"https://tests.musitu.invalid","aud":"musitu-tests","sub":"x",
         "tenant_id":"tenant-alpha","jti":"tampered","iat":now,"exp":now+timedelta(minutes=5)},
        _PRIVATE, algorithm="RS256", headers={"kid": "test-key-1"})
    damaged = token[:-3] + ("abc" if token[-3:] != "abc" else "xyz")
    with pytest.raises(AuthenticationError):
        _AUTH.authenticate(damaged)


def test_metrics_route_requires_operator_scope():
    with pytest.raises(AuthorizationError):
        metrics_payload(make_test_principal("tenant-alpha"))
    payload, content_type = metrics_payload(
        make_test_principal("tenant-alpha", {"observability:read"})
    )
    assert isinstance(payload, bytes) and len(payload) > 0
    assert "text/plain" in content_type


@pytest.mark.skipif(os.getenv("MUSITU_REQUIRE_RLS_RUNTIME") != "1", reason="requires dedicated non-bypass runtime DB role")
def test_database_runtime_role_is_non_owner_and_rls_denies_missing_context(dsn):
    principal = make_test_principal("tenant-rls-check")
    Store(dsn, principal).put("private", {"value": "scoped"}, expected_version=0)
    with psycopg.connect(dsn) as conn:
        superuser, bypass = conn.execute(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user"
        ).fetchone()
        assert not superuser and not bypass
        # No transaction-local tenant claim means the policy exposes no tenant rows.
        assert conn.execute("SELECT count(*) FROM musitu_kv").fetchone()[0] == 0
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0



def test_audit_telemetry_rejects_sensitive_fields_and_dynamic_labels():
    principal = make_test_principal("tenant-alpha")
    with pytest.raises(ValueError):
        audit_event("request.finished", principal, tenant_id="tenant-alpha")
    with pytest.raises(ValueError):
        audit_event("request.finished", principal, prompt="must-not-be-logged")
    with pytest.raises(ValueError):
        with request_span("reasoning", "user prompt text", principal):
            pass


def test_overlapping_jwt_keyring_supports_rotation():
    import jwt
    from datetime import datetime, timedelta, timezone
    from tests.auth_helpers import _PRIVATE, _PUBLIC
    now = datetime.now(timezone.utc)
    claims = {
        "iss":"https://tests.musitu.invalid", "aud":"musitu-tests", "sub":"rotating-subject",
        "tenant_id":"tenant-rotate", "jti":"rotation-test", "iat":now,
        "exp":now + timedelta(minutes=5), "scopes":["memory:read"], "roles":[],
    }
    token = jwt.encode(claims, _PRIVATE, algorithm="RS256", headers={"kid":"key-2"})
    rotated = JWTAuthenticator({"key-1":_PUBLIC, "key-2":_PUBLIC}, "https://tests.musitu.invalid", "musitu-tests")
    assert rotated.authenticate(token).tenant_id == "tenant-rotate"
    with pytest.raises(AuthenticationError):
        _AUTH.authenticate(token)
