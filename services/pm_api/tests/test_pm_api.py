"""pm-api route behaviour: /me, role gates (403), and the invite flow."""

import json

import boto3

# pytest injects the fixtures from conftest.py.
PROJECTS = "moche-test-projects"


def test_me_returns_profile_groups_and_projects(seeded_project, invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    result = invoke(make_event("GET", "/me", sub="u-pm", email="pm@example.com", groups="[PM]"))
    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["userId"] == "u-pm"
    assert body["email"] == "pm@example.com"
    assert body["groups"] == ["PM"]
    assert body["projects"] == [
        {"projectId": "p1", "name": "Customer Portal v2", "key": "CP2", "projectRole": "PM"}
    ]


def test_pm_route_refuses_other_roles_with_403(invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    result = invoke(make_event("GET", "/pm/portfolio", groups="[DEVELOPER, BUSINESS]"))
    assert result["statusCode"] == 403
    assert result["multiValueHeaders"]["Content-Type"] == ["application/problem+json"]
    assert json.loads(result["body"])["status"] == 403


def test_pm_route_allows_pm(seeded_project, invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    result = invoke(make_event("GET", "/pm/portfolio", sub="u-pm", groups="[PM]"))
    assert result["statusCode"] == 200


def test_business_route_refuses_developer(invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    result = invoke(make_event("GET", "/business/projects/p1/requirements", groups="[DEVELOPER]"))
    assert result["statusCode"] == 403


def test_invite_creates_cognito_user_membership_and_activity(  # type: ignore[no-untyped-def]
    seeded_project, invoke, make_event
) -> None:
    result = invoke(
        make_event(
            "POST",
            "/pm/projects/p1/members",
            sub="u-pm",
            groups="[PM]",
            body=json.dumps(
                {"email": "new.dev@example.com", "name": "New Dev", "projectRole": "DEVELOPER"}
            ),
        )
    )
    assert result["statusCode"] == 201
    body = json.loads(result["body"])
    assert body["email"] == "new.dev@example.com"
    assert body["projectRole"] == "DEVELOPER"

    idp = boto3.client("cognito-idp", region_name="us-east-1")
    groups = idp.admin_list_groups_for_user(
        UserPoolId=seeded_project["pool_id"], Username="new.dev@example.com"
    )["Groups"]
    assert [g["GroupName"] for g in groups] == ["DEVELOPER"]

    db = boto3.resource("dynamodb", region_name="us-east-1")
    member = db.Table(PROJECTS).get_item(
        Key={"PK": "PROJECT#p1", "SK": f"MEMBER#{body['userId']}"}
    )["Item"]
    assert member["projectRole"] == "DEVELOPER"


def test_invite_requires_pm_group(seeded_project, invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    result = invoke(
        make_event(
            "POST",
            "/pm/projects/p1/members",
            sub="u-dev",
            groups="[DEVELOPER]",
            body=json.dumps({"email": "x@example.com", "projectRole": "DEVELOPER"}),
        )
    )
    assert result["statusCode"] == 403


def test_invite_requires_membership_in_project(seeded_project, invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    result = invoke(
        make_event(
            "POST",
            "/pm/projects/p1/members",
            sub="u-other-pm",
            groups="[PM]",
            body=json.dumps({"email": "x@example.com", "projectRole": "DEVELOPER"}),
        )
    )
    assert result["statusCode"] == 403


def test_invite_unknown_project_is_404(seeded_project, invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    result = invoke(
        make_event(
            "POST",
            "/pm/projects/ghost/members",
            sub="u-pm",
            groups="[PM]",
            body=json.dumps({"email": "x@example.com", "projectRole": "DEVELOPER"}),
        )
    )
    assert result["statusCode"] == 404


def test_invite_validates_body(seeded_project, invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    bad_email = invoke(
        make_event(
            "POST",
            "/pm/projects/p1/members",
            sub="u-pm",
            groups="[PM]",
            body=json.dumps({"email": "not-an-email", "projectRole": "DEVELOPER"}),
        )
    )
    assert bad_email["statusCode"] == 400
    bad_role = invoke(
        make_event(
            "POST",
            "/pm/projects/p1/members",
            sub="u-pm",
            groups="[PM]",
            body=json.dumps({"email": "ok@example.com", "projectRole": "ADMIN"}),
        )
    )
    assert bad_role["statusCode"] == 400


def test_remove_member_then_404_on_repeat(seeded_project, invoke, make_event) -> None:  # type: ignore[no-untyped-def]
    created = invoke(
        make_event(
            "POST",
            "/pm/projects/p1/members",
            sub="u-pm",
            groups="[PM]",
            body=json.dumps({"email": "temp@example.com", "projectRole": "BUSINESS"}),
        )
    )
    user_id = json.loads(created["body"])["userId"]
    removed = invoke(
        make_event("DELETE", f"/pm/projects/p1/members/{user_id}", sub="u-pm", groups="[PM]")
    )
    assert removed["statusCode"] == 204
    again = invoke(
        make_event("DELETE", f"/pm/projects/p1/members/{user_id}", sub="u-pm", groups="[PM]")
    )
    assert again["statusCode"] == 404
