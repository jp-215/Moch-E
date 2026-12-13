"""Caller identity from the API Gateway Cognito authorizer (§4, §9.1).

The REST authorizer validates the token; Lambdas read `sub`, `email` and
`cognito:groups` from the authorizer claims. This is check #1 of two — the
rule check per action is `permissions.py` (check #2).
"""

from dataclasses import dataclass
from typing import Any

from moche_common.constants import Role
from moche_common.problems import ProblemError


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    email: str
    groups: frozenset[Role]

    def has_any(self, *roles: Role) -> bool:
        return any(role in self.groups for role in roles)


def _parse_groups(raw: object) -> frozenset[Role]:
    if isinstance(raw, list):
        names = [str(g) for g in raw]
    elif isinstance(raw, str):
        # The authorizer flattens the list to "[PM, DEVELOPER]" or "PM,DEVELOPER".
        names = [g.strip() for g in raw.strip("[] ").split(",") if g.strip()]
    else:
        names = []
    valid = {r.value for r in Role}
    return frozenset(Role(n) for n in names if n in valid)


def auth_from_event(event: dict[str, Any]) -> AuthContext:
    claims = (event.get("requestContext") or {}).get("authorizer", {}).get("claims") or {}
    user_id = claims.get("sub")
    if not user_id:
        raise ProblemError(401, "Missing authorizer claims.")
    return AuthContext(
        user_id=str(user_id),
        email=str(claims.get("email", "")),
        groups=_parse_groups(claims.get("cognito:groups")),
    )


def require_group(auth: AuthContext, *roles: Role) -> None:
    """403 unless the caller is in at least one of the given groups."""
    if not auth.has_any(*roles):
        allowed = ", ".join(sorted(r.value for r in roles))
        raise ProblemError(403, f"This action requires one of the roles: {allowed}.")
