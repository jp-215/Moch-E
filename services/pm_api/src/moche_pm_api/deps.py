"""Shared wiring for pm-api routes: repositories, auth, membership checks."""

import os
from functools import cache
from typing import TYPE_CHECKING, Any

import boto3
from moche_common.auth import AuthContext, auth_from_event, require_group
from moche_common.constants import Role
from moche_common.problems import ProblemError
from moche_common.repo_activities import ActivitiesRepository
from moche_common.repo_reports import ReportsRepository
from moche_common.repo_requirements import RequirementsRepository
from moche_common.repo_sources import SourcesRepository
from moche_common.repo_tasks import TasksRepository
from moche_common.repositories import ProjectsRepository

if TYPE_CHECKING:
    from mypy_boto3_cognito_idp.client import CognitoIdentityProviderClient


@cache
def repos() -> dict[str, Any]:
    db = boto3.resource("dynamodb")
    activities_table = os.environ["ACTIVITIES_TABLE"]
    return {
        "projects": ProjectsRepository(db, os.environ["PROJECTS_TABLE"], activities_table),
        "requirements": RequirementsRepository(
            db, os.environ["REQUIREMENTS_TABLE"], activities_table
        ),
        "tasks": TasksRepository(db, os.environ["DEVTASKS_TABLE"], activities_table),
        "sources": SourcesRepository(db, os.environ["SOURCES_TABLE"], activities_table),
        "reports": ReportsRepository(db, os.environ["STATUSREPORTS_TABLE"], activities_table),
        "activities": ActivitiesRepository(db, activities_table),
    }


def projects_repo() -> ProjectsRepository:
    repo: ProjectsRepository = repos()["projects"]
    return repo


def requirements_repo() -> RequirementsRepository:
    repo: RequirementsRepository = repos()["requirements"]
    return repo


def tasks_repo() -> TasksRepository:
    repo: TasksRepository = repos()["tasks"]
    return repo


def sources_repo() -> SourcesRepository:
    repo: SourcesRepository = repos()["sources"]
    return repo


def reports_repo() -> ReportsRepository:
    repo: ReportsRepository = repos()["reports"]
    return repo


def activities_repo() -> ActivitiesRepository:
    repo: ActivitiesRepository = repos()["activities"]
    return repo


@cache
def cognito_client() -> "CognitoIdentityProviderClient":
    return boto3.client("cognito-idp")


def auth_of(event: dict[str, Any]) -> AuthContext:
    return auth_from_event(event)


def require_member(auth: AuthContext, project_id: str) -> dict[str, Any]:
    """Any-role membership gate: 404 unknown project, 403 non-member."""
    if projects_repo().get_project(project_id) is None:
        raise ProblemError(404, "Project not found.")
    member = projects_repo().get_member(project_id, auth.user_id)
    if member is None:
        raise ProblemError(403, "You are not a member of this project.")
    return member


def require_role_member(auth: AuthContext, project_id: str, *roles: Role) -> dict[str, Any]:
    require_group(auth, *roles)
    return require_member(auth, project_id)
