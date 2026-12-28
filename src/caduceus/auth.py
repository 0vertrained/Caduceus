"""Who is acting, and in which role: a fixed roster chosen by the X-Caduceus-User header in development and the demo,
or an OIDC bearer token verified against the provider's keys, with the role from a claim."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import jwt


class Role(StrEnum):
    PA_SPECIALIST = "pa_specialist"
    CLINICIAN = "clinician"
    ADMIN = "admin"
    AUDITOR = "auditor"
    AGENT_RUNTIME = "agent_runtime"


@dataclass(frozen=True)
class Principal:
    id: str
    name: str
    role: Role
    clinician_id: str | None = None


AGENT = Principal("caduceus-agent", "Caduceus", Role.AGENT_RUNTIME)

DEV_USERS: dict[str, Principal] = {
    "dolores": Principal("dolores", "Dolores Montoya", Role.PA_SPECIALIST),
    "dr.reyes": Principal("dr.reyes", "Dr. Ana Reyes", Role.CLINICIAN, "pract-reyes"),
    "dr.lee": Principal("dr.lee", "Dr. Marcus Lee", Role.CLINICIAN, "pract-lee"),
    "dr.patel": Principal("dr.patel", "Dr. Priya Patel", Role.CLINICIAN, "pract-patel"),
    "avery": Principal("avery", "Avery Chen", Role.ADMIN),
    "sam": Principal("sam", "Sam Whitlock", Role.AUDITOR),
}


class AuthError(Exception):
    """The request's sign-in is missing or not valid."""


def verified_claims(jwks: jwt.PyJWKClient, token: str, issuer: str | None, audience: str | None) -> dict[str, Any]:
    """What the provider says about who holds this token, or AuthError. The API and the tool servers both ask here."""
    try:
        key = jwks.get_signing_key_from_jwt(token).key
        # A token with no expiry would be good forever, and one with no subject names no one: both are refused.
        claims: dict[str, Any] = jwt.decode(token, key, algorithms=["RS256", "ES256"], audience=audience, issuer=issuer,
                                            options={"require": ["exp", "iss", "aud", "sub"]})
    except jwt.PyJWTError as e:
        raise AuthError(f"invalid token: {type(e).__name__}") from e
    if not isinstance(claims["sub"], str) or not claims["sub"]:
        raise AuthError("token has no subject")
    return claims


class Authenticator:
    def __init__(self, mode: str = "dev", jwks_url: str | None = None, issuer: str | None = None,
                 audience: str | None = None, role_claim: str = "caduceus_role"):
        if mode not in ("dev", "demo", "oidc"):
            raise ValueError("auth mode must be dev, demo or oidc")
        if mode == "oidc" and not (jwks_url and issuer and audience):
            raise ValueError("oidc mode needs jwks_url, issuer and audience")
        self.mode = mode
        self._jwks = jwt.PyJWKClient(jwks_url) if mode == "oidc" and jwks_url else None
        self._issuer, self._audience, self._role_claim = issuer, audience, role_claim

    def authenticate(self, dev_user: str | None, authorization: str | None) -> Principal:
        if self.mode in ("dev", "demo"):
            principal = DEV_USERS.get(dev_user or "")
            if principal is None:
                raise AuthError("unknown development user")
            return principal
        if not authorization or not authorization.lower().startswith("bearer "):
            raise AuthError("missing bearer token")
        claims = verified_claims(self._jwks, authorization.split(" ", 1)[1],  # type: ignore[arg-type]
                                 self._issuer, self._audience)
        try:
            role = Role(claims[self._role_claim])
        except (KeyError, ValueError) as e:
            raise AuthError("token has no valid role claim") from e
        if role == Role.AGENT_RUNTIME:
            raise AuthError("service identities cannot sign in to the user interface")
        return Principal(claims["sub"], claims.get("name", claims["sub"]), role, claims.get("clinician_id"))
