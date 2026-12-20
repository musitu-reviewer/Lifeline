"""Test-only issuer; private key is generated in process and never used outside tests."""
from datetime import datetime, timedelta, timezone
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

from musitu_infra.security import JWTAuthenticator

_PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC = _PRIVATE.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo,
).decode()
_AUTH = JWTAuthenticator({"test-key-1": _PUBLIC}, issuer="https://tests.musitu.invalid", audience="musitu-tests")


def make_test_principal(tenant_id: str, scopes: set[str] | None = None):
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "iss": "https://tests.musitu.invalid",
            "aud": "musitu-tests",
            "sub": "test-subject",
            "tenant_id": tenant_id,
            "jti": uuid.uuid4().hex,
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "scopes": sorted(scopes or {
                "store:read", "store:write", "store:delete",
                "memory:read", "memory:write", "orchestration:invoke", "events:read", "events:write", "models:invoke", "models:qualify",
            }),
            "roles": ["test"],
        },
        _PRIVATE,
        algorithm="RS256",
        headers={"kid": "test-key-1"},
    )
    return _AUTH.authenticate(token)
