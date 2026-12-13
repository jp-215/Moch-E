"""Authorizer-claims parsing (§9.1)."""

from typing import Any

import pytest
from moche_common.auth import auth_from_event, require_group
from moche_common.constants import Role
from moche_common.problems import ProblemError


def event_with_claims(claims: dict[str, Any]) -> dict[str, Any]:
    return {"requestContext": {"authorizer": {"claims": claims}}}


def test_parses_sub_email_and_bracketed_groups() -> None:
    auth = auth_from_event(
        event_with_claims(
            {"sub": "u-1", "email": "pm@example.com", "cognito:groups": "[PM, DEVELOPER]"}
        )
    )
    assert auth.user_id == "u-1"
    assert auth.email == "pm@example.com"
    assert auth.groups == frozenset({Role.PM, Role.DEVELOPER})


def test_parses_plain_and_list_groups() -> None:
    assert auth_from_event(
        event_with_claims({"sub": "u", "cognito:groups": "BUSINESS"})
    ).groups == frozenset({Role.BUSINESS})
    assert auth_from_event(
        event_with_claims({"sub": "u", "cognito:groups": ["PM"]})
    ).groups == frozenset({Role.PM})


def test_no_groups_and_unknown_groups_are_empty() -> None:
    assert auth_from_event(event_with_claims({"sub": "u"})).groups == frozenset()
    assert (
        auth_from_event(event_with_claims({"sub": "u", "cognito:groups": "[ADMIN]"})).groups
        == frozenset()
    )


def test_missing_sub_is_401() -> None:
    with pytest.raises(ProblemError) as excinfo:
        auth_from_event(event_with_claims({}))
    assert excinfo.value.status == 401


def test_require_group_refuses_with_403() -> None:
    auth = auth_from_event(event_with_claims({"sub": "u", "cognito:groups": "DEVELOPER"}))
    require_group(auth, Role.DEVELOPER, Role.PM)
    with pytest.raises(ProblemError) as excinfo:
        require_group(auth, Role.PM)
    assert excinfo.value.status == 403
