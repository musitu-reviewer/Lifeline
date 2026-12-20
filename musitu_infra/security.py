"""Authentication and authorization boundary for MUSITU services.

The service must derive tenant identity from a verified access token, never from
request parameters. Tokens are RS256-only, issuer/audience constrained and short-lived.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Any

import jwt


class AuthenticationError(PermissionError):
    """Access token is absent, malformed, expired, or not trusted."""


class AuthorizationError(PermissionError):
    """The authenticated principal lacks the requested permission."""


_TENANT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_SCOPE = re.compile(r"^[a-z][a-z0-9_-]*:[a-z][a-z0-9_-]*$")


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str
    tenant_id: str
    scopes: frozenset[str]
    roles: frozenset[str]
    token_id: str

    def __post_init__(self) -> None:
        if not self.subject or len(self.subject) > 256:
            raise AuthenticationError("invalid subject")
        if not _TENANT.fullmatch(self.tenant_id):
            raise AuthenticationError("invalid tenant claim")
        if any(not _SCOPE.fullmatch(scope) for scope in self.scopes):
            raise AuthenticationError("invalid scope claim")
        if any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", role) for role in self.roles):
            raise AuthenticationError("invalid role claim")

    @property
    def tenant_fingerprint(self) -> str:
        """Stable pseudonymous tenant tag for logs; never log tenant identifiers."""
        return hashlib.sha256(self.tenant_id.encode("utf-8")).hexdigest()[:32]

    def require(self, scope: str) -> None:
        if scope not in self.scopes:
            raise AuthorizationError("required scope is missing")

    def require_role(self, role: str) -> None:
        if role not in self.roles:
            raise AuthorizationError("required role is missing")


class JWTAuthenticator:
    """Validate externally issued access tokens using an RS256 public key."""

    def __init__(
        self, public_key: str | bytes | dict[str, str | bytes], issuer: str,
        audience: str, leeway_seconds: int = 5,
    ):
        if not public_key or not issuer or not audience or not 0 <= leeway_seconds <= 30:
            raise ValueError("invalid authentication configuration")
        if isinstance(public_key, dict):
            if not all(isinstance(k, str) and k and isinstance(v, (str, bytes)) and v for k, v in public_key.items()):
                raise ValueError("invalid verification key ring")
            self.public_keys = dict(public_key)
            self.public_key = None
        else:
            self.public_keys = None
            self.public_key = public_key
        self.issuer = issuer
        self.audience = audience
        self.leeway_seconds = leeway_seconds

    def authenticate(self, token: str) -> Principal:
        if not isinstance(token, str) or not token or len(token) > 16384:
            raise AuthenticationError("invalid bearer token")
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256":
                raise AuthenticationError("unsupported token algorithm")
            if self.public_keys is not None:
                key_id = header.get("kid")
                if not isinstance(key_id, str) or key_id not in self.public_keys:
                    raise AuthenticationError("unknown token signing key")
                verification_key = self.public_keys[key_id]
            else:
                verification_key = self.public_key
            claims: dict[str, Any] = jwt.decode(
                token,
                verification_key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                leeway=self.leeway_seconds,
                options={"require": ["iss", "aud", "exp", "iat", "sub", "jti", "tenant_id"]},
            )
            raw_scopes = claims.get("scopes", claims.get("scope", []))
            if isinstance(raw_scopes, str):
                scopes = frozenset(raw_scopes.split())
            elif isinstance(raw_scopes, list) and all(isinstance(x, str) for x in raw_scopes):
                scopes = frozenset(raw_scopes)
            else:
                raise AuthenticationError("invalid scope claim")
            raw_roles = claims.get("roles", [])
            if not isinstance(raw_roles, list) or not all(isinstance(x, str) for x in raw_roles):
                raise AuthenticationError("invalid role claim")
            principal = Principal(
                subject=claims["sub"],
                tenant_id=claims["tenant_id"],
                scopes=scopes,
                roles=frozenset(raw_roles),
                token_id=claims["jti"],
            )
        except AuthenticationError:
            raise
        except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
            raise AuthenticationError("access token validation failed") from exc
        return principal
