"""Shared routes: any project member (§9.2)."""

import json
from typing import Any

from aws_lambda_powertools.event_handler.api_gateway import Router
from moche_common.constants import Role, SourceType
from moche_common.insights import (
    business_status,
    epic_rollups,
    gather_snapshot,
    pending_actions_for,
    project_rag,
)
from moche_common.permissions import AuditScope, audit_scope
from moche_common.problems import ProblemError

from moche_pm_api import deps

router = Router()  # type: ignore[no-untyped-call]


def _snapshot(project_id: str) -> Any:
    return gather_snapshot(
        deps.projects_repo(), deps.requirements_repo(), deps.tasks_repo(), project_id
    )


@router.get("/me")
def get_me() -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    return {
        "userId": auth.user_id,
        "email": auth.email,
        "groups": sorted(g.value for g in auth.groups),
        "projects": deps.projects_repo().list_projects_for_user(auth.user_id),
    }


@router.get("/projects")
def list_projects() -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    return {"projects": deps.projects_repo().list_projects_for_user(auth.user_id)}


@router.get("/projects/<project_id>")
def project_overview(project_id: str) -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_member(auth, project_id)
    snapshot = _snapshot(project_id)
    return {
        "project": {
            "projectId": project_id,
            "name": snapshot.project.get("name"),
            "key": snapshot.project.get("key"),
            "description": snapshot.project.get("description"),
            "timezone": snapshot.project.get("timezone"),
            "version": int(snapshot.project.get("version", 1)),
        },
        "rag": project_rag(snapshot),
        "epics": epic_rollups(snapshot),
        "members": [
            {
                "userId": m.get("userId"),
                "email": m.get("email"),
                "name": m.get("name"),
                "projectRole": m.get("projectRole"),
            }
            for m in snapshot.members
        ],
    }


@router.get("/projects/<project_id>/status")
def project_status(project_id: str) -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_member(auth, project_id)
    return business_status(_snapshot(project_id))


@router.get("/projects/<project_id>/activities")
def project_activities(project_id: str) -> dict[str, Any]:
    """Audit log, filtered by role (§4 row 25)."""
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_member(auth, project_id)
    params = router.current_event.query_string_parameters or {}
    limit = min(int(params.get("limit", "100")), 200)

    scopes = {audit_scope(role) for role in auth.groups}
    if AuditScope.ALL in scopes:
        items, cursor = deps.activities_repo().list_project(project_id, limit=limit)
        entity_type = params.get("entityType")
        entity_id = params.get("entityId")
        actor = params.get("actor")
        act_type = params.get("type")
        if entity_type and entity_id:
            items = deps.activities_repo().list_entity(entity_type, entity_id, limit=limit)
            cursor = None
        if actor:
            items = [a for a in items if a.get("actor", {}).get("id") == actor]
        if act_type:
            items = [a for a in items if a.get("type") == act_type]
        return {"activities": items, "cursor": json.dumps(cursor) if cursor else None}

    allowed: list[dict[str, Any]] = []
    if AuditScope.OWN_TASKS in scopes:
        my_tasks = deps.tasks_repo().list_for_assignee(auth.user_id)
        for task in my_tasks:
            allowed += deps.activities_repo().list_entity("TASK", task["taskKey"], limit=50)
    if AuditScope.OWN_REQUIREMENTS in scopes:
        reqs = deps.requirements_repo().list_all(project_id)
        for req in reqs:
            if req.get("authorId") == auth.user_id or req.get("businessOwnerId") == auth.user_id:
                allowed += deps.activities_repo().list_entity(
                    "REQUIREMENT", req["reqKey"], limit=50
                )
    allowed = [a for a in allowed if str(a.get("PK")) == f"PROJECT#{project_id}"]
    allowed.sort(key=lambda a: str(a.get("createdAt")), reverse=True)
    return {"activities": allowed[:limit], "cursor": None}


@router.get("/projects/<project_id>/pending-actions")
def pending_actions(project_id: str) -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_member(auth, project_id)
    actions = pending_actions_for(
        _snapshot(project_id),
        deps.requirements_repo(),
        deps.reports_repo(),
        user_id=auth.user_id,
        groups=auth.groups,
    )
    return {"actions": actions}


@router.post("/projects/<project_id>/sources")
def capture_source(project_id: str) -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_member(auth, project_id)
    body = router.current_event.json_body or {}
    type_raw = str(body.get("type", "")).upper()
    if type_raw not in {t.value for t in SourceType}:
        raise ProblemError(400, f"type must be one of {sorted(t.value for t in SourceType)}.")
    role = sorted(auth.groups, key=lambda r: r.value)[0] if auth.groups else Role.BUSINESS
    source = deps.sources_repo().capture(
        project_id=project_id,
        source_type=SourceType(type_raw),
        title=str(body.get("title", "")),
        occurred_at=body.get("occurredAt"),
        content=str(body.get("content", "")),
        participants=list(body.get("participants") or []),
        decisions=list(body.get("decisions") or []),
        action_items=list(body.get("actionItems") or []),
        fields=dict(body.get("fields") or {}),
        supersedes=body.get("supersedes"),
        captured_by=auth.user_id,
        captured_by_role=role,
        request_id=str(
            (router.current_event.raw_event.get("requestContext") or {}).get("requestId", "")
        ),
    )
    return {"sourceId": source["sourceId"], "type": source["type"], "title": source["title"]}


@router.get("/projects/<project_id>/sources")
def list_sources(project_id: str) -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_member(auth, project_id)
    params = router.current_event.query_string_parameters or {}
    sources = deps.sources_repo().list_project(project_id, params.get("type"))
    return {
        "sources": [
            {
                "sourceId": s["sourceId"],
                "type": s["type"],
                "title": s["title"],
                "occurredAt": s.get("occurredAt"),
                "capturedBy": s.get("capturedBy"),
                "supersedes": s.get("supersedes"),
            }
            for s in sources
        ]
    }


@router.get("/projects/<project_id>/sources/<source_id>")
def get_source(project_id: str, source_id: str) -> dict[str, Any]:
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_member(auth, project_id)
    source = deps.sources_repo().get(project_id, source_id)
    if source is None:
        raise ProblemError(404, "Source not found.")
    return {k: v for k, v in source.items() if k not in ("PK", "SK", "GSI1PK", "GSI1SK")}
