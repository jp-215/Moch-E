"""pm-api: shared routes (/me, /projects), PM routes (/pm/*) and business
routes (/business/*). Phase 1 ships identity: profile, project listing, the
invite flow, and role gates that return 403 with problem+json.
"""

import json
import os
from functools import cache
from typing import TYPE_CHECKING, Any

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.event_handler import (
    APIGatewayRestResolver,
    CORSConfig,
    Response,
)
from aws_lambda_powertools.utilities.typing import LambdaContext
from moche_common.auth import AuthContext, auth_from_event, require_group
from moche_common.constants import Role
from moche_common.problems import PROBLEM_CONTENT_TYPE, ProblemError
from moche_common.repositories import ProjectsRepository

if TYPE_CHECKING:
    from mypy_boto3_cognito_idp.client import CognitoIdentityProviderClient

logger = Logger(service="pm-api")
tracer = Tracer(service="pm-api")

cors = CORSConfig(
    allow_origin=os.environ.get("CORS_ORIGIN", "http://localhost:5173"),
    extra_origins=[o for o in os.environ.get("CORS_EXTRA_ORIGINS", "").split(",") if o],
    allow_headers=["Authorization"],
    max_age=300,
)
app = APIGatewayRestResolver(cors=cors)


@cache
def get_repo() -> ProjectsRepository:
    db = boto3.resource("dynamodb")
    return ProjectsRepository(db, os.environ["PROJECTS_TABLE"], os.environ["ACTIVITIES_TABLE"])


@cache
def get_cognito() -> "CognitoIdentityProviderClient":
    return boto3.client("cognito-idp")


def current_auth() -> AuthContext:
    return auth_from_event(app.current_event.raw_event)


def require_pm_member(auth: AuthContext, project_id: str) -> None:
    """PM group + membership in this project (§4: checks happen in the Lambda)."""
    require_group(auth, Role.PM)
    if get_repo().get_project(project_id) is None:
        raise ProblemError(404, "Project not found.")
    if get_repo().get_member(project_id, auth.user_id) is None:
        raise ProblemError(403, "You are not a member of this project.")


@app.exception_handler(ProblemError)  # type: ignore[untyped-decorator]
def handle_problem(error: ProblemError) -> Response[str]:
    return Response(
        status_code=error.status,
        content_type=PROBLEM_CONTENT_TYPE,
        body=json.dumps(error.to_dict()),
    )


@app.get("/me")
def get_me() -> dict[str, Any]:
    auth = current_auth()
    return {
        "userId": auth.user_id,
        "email": auth.email,
        "groups": sorted(g.value for g in auth.groups),
        "projects": get_repo().list_projects_for_user(auth.user_id),
    }


@app.get("/projects")
def list_projects() -> dict[str, Any]:
    auth = current_auth()
    return {"projects": get_repo().list_projects_for_user(auth.user_id)}


@app.get("/pm/portfolio")
def pm_portfolio() -> dict[str, Any]:
    auth = current_auth()
    require_group(auth, Role.PM)
    # Rollups and RAG arrive in Phase 3; Phase 1 returns the PM's projects.
    return {"projects": get_repo().list_projects_for_user(auth.user_id)}


@app.post("/pm/projects/<project_id>/members")
def invite_member(project_id: str) -> Response[str]:
    auth = current_auth()
    require_pm_member(auth, project_id)
    body = app.current_event.json_body or {}
    email = str(body.get("email", "")).strip().lower()
    name = str(body.get("name", "")).strip()
    role_raw = str(body.get("projectRole", "")).strip().upper()
    if not email or "@" not in email:
        raise ProblemError(400, "A valid email is required.")
    if role_raw not in {r.value for r in Role}:
        raise ProblemError(400, "projectRole must be PM, DEVELOPER or BUSINESS.")
    project_role = Role(role_raw)

    user_id = _ensure_cognito_user(email, project_role)
    member = get_repo().add_member(
        project_id=project_id,
        user_id=user_id,
        email=email,
        name=name or email,
        project_role=project_role,
        invited_by_id=auth.user_id,
        invited_by_role=Role.PM,
        request_id=app.current_event.request_context.request_id,
    )
    logger.info("member invited", project_id=project_id, email=email, role=project_role.value)
    return Response(
        status_code=201,
        content_type="application/json",
        body=json.dumps(
            {
                "userId": member["userId"],
                "email": member["email"],
                "projectRole": member["projectRole"],
            }
        ),
    )


@app.delete("/pm/projects/<project_id>/members/<user_id>")
def remove_member(project_id: str, user_id: str) -> Response[str]:
    auth = current_auth()
    require_pm_member(auth, project_id)
    get_repo().remove_member(
        project_id=project_id,
        user_id=user_id,
        removed_by_id=auth.user_id,
        removed_by_role=Role.PM,
        request_id=app.current_event.request_context.request_id,
    )
    return Response(status_code=204, content_type="application/json", body="")


@app.get("/business/projects/<project_id>/requirements")
def business_requirements(project_id: str) -> dict[str, Any]:
    auth = current_auth()
    require_group(auth, Role.BUSINESS)
    if get_repo().get_member(project_id, auth.user_id) is None:
        raise ProblemError(403, "You are not a member of this project.")
    # The requirement tracker arrives in Phase 2.
    return {"requirements": [], "cursor": None}


def _ensure_cognito_user(email: str, group: Role) -> str:
    """Create the Cognito user if needed and put them in the role group."""
    cognito = get_cognito()
    pool_id = os.environ["USER_POOL_ID"]
    try:
        existing = cognito.admin_get_user(UserPoolId=pool_id, Username=email)
        attrs = {a["Name"]: a["Value"] for a in existing.get("UserAttributes", []) if "Value" in a}
        user_id = attrs.get("sub", "")
    except cognito.exceptions.UserNotFoundException:
        created = cognito.admin_create_user(
            UserPoolId=pool_id,
            Username=email,
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
            ],
        )
        attrs = {
            a["Name"]: a["Value"] for a in created["User"].get("Attributes", []) if "Value" in a
        }
        user_id = attrs.get("sub", "")
    if not user_id:
        raise ProblemError(500, "Could not resolve the invited user's id.")
    cognito.admin_add_user_to_group(UserPoolId=pool_id, Username=email, GroupName=group.value)
    return user_id


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler
def lambda_handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return app.resolve(event, context)
