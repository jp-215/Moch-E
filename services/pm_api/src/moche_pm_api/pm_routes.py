"""PM routes (§9.2): PM group required on every route here."""

import json
import re
from typing import Any

from aws_lambda_powertools.event_handler.api_gateway import Router
from moche_common.constants import (
    ActorType,
    Priority,
    ReportType,
    RequirementStatus,
    Role,
    TaskStatus,
    TaskType,
)
from moche_common.insights import (
    build_report_content,
    gather_snapshot,
    governance_queue,
    health_list,
    project_rag,
    task_traces_to_approved,
    traceability,
)
from moche_common.problems import ProblemError

from moche_pm_api import deps

router = Router()  # type: ignore[no-untyped-call]

# "2 to 6 capital letters" (§8) — the brief's own example CP2 includes a
# digit, so letters first, digits allowed after.
PROJECT_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,5}$")


def _auth_pm(project_id: str | None = None) -> Any:
    auth = deps.auth_of(router.current_event.raw_event)
    if project_id is None:
        from moche_common.auth import require_group

        require_group(auth, Role.PM)
    else:
        deps.require_role_member(auth, project_id, Role.PM)
    return auth


def _body() -> dict[str, Any]:
    return dict(router.current_event.json_body or {})


def _request_id() -> str:
    return str((router.current_event.raw_event.get("requestContext") or {}).get("requestId", ""))


def _expected_version(body: dict[str, Any]) -> int:
    try:
        return int(body["expectedVersion"])
    except (KeyError, TypeError, ValueError):
        raise ProblemError(400, "expectedVersion is required for writes.") from None


def _snapshot(project_id: str) -> Any:
    return gather_snapshot(
        deps.projects_repo(), deps.requirements_repo(), deps.tasks_repo(), project_id
    )


# ------------------------------------------------------------------ projects


@router.post("/pm/projects")
def create_project() -> tuple[dict[str, Any], int]:
    auth = _auth_pm()
    body = _body()
    name = str(body.get("name", "")).strip()
    key = str(body.get("key", "")).strip().upper()
    if not name:
        raise ProblemError(400, "A project name is required.")
    if not PROJECT_KEY_RE.match(key):
        raise ProblemError(
            400, "The key must be 2-6 characters: capital letters then digits, like CP2."
        )
    project = deps.projects_repo().create_project(
        name=name,
        key=key,
        description=str(body.get("description", "")),
        timezone=str(body.get("timezone", "America/Los_Angeles")),
        creator_id=auth.user_id,
        creator_email=auth.email,
        creator_name=str(body.get("creatorName", auth.email)),
        request_id=_request_id(),
    )
    return {
        "projectId": project["projectId"],
        "name": project["name"],
        "key": project["key"],
        "version": 1,
    }, 201


@router.patch("/pm/projects/<project_id>")
def update_project(project_id: str) -> dict[str, Any]:
    auth = _auth_pm(project_id)
    body = _body()
    version = _expected_version(body)
    allowed = {"name", "description", "timezone", "healthThresholds"}
    sets = {k: v for k, v in body.items() if k in allowed}
    if not sets:
        raise ProblemError(400, f"Nothing to update; allowed fields: {sorted(allowed)}.")
    project = deps.projects_repo().get_project(project_id) or {}
    deps.projects_repo().update_project(
        project_id,
        sets,
        expected_version=version,
        actor_id=auth.user_id,
        actor_role=Role.PM,
        before={k: project.get(k) for k in sets},
        request_id=_request_id(),
    )
    return {"projectId": project_id, "version": version + 1}


# ------------------------------------------------------------------- members


@router.post("/pm/projects/<project_id>/members")
def invite_member(project_id: str) -> tuple[dict[str, Any], int]:
    auth = _auth_pm(project_id)
    body = _body()
    email = str(body.get("email", "")).strip().lower()
    name = str(body.get("name", "")).strip()
    role_raw = str(body.get("projectRole", "")).strip().upper()
    if not email or "@" not in email:
        raise ProblemError(400, "A valid email is required.")
    if role_raw not in {r.value for r in Role}:
        raise ProblemError(400, "projectRole must be PM, DEVELOPER or BUSINESS.")
    project_role = Role(role_raw)
    user_id = _ensure_cognito_user(email, project_role)
    member = deps.projects_repo().add_member(
        project_id=project_id,
        user_id=user_id,
        email=email,
        name=name or email,
        project_role=project_role,
        invited_by_id=auth.user_id,
        invited_by_role=Role.PM,
        request_id=_request_id(),
    )
    return (
        {
            "userId": member["userId"],
            "email": member["email"],
            "projectRole": member["projectRole"],
        },
        201,
    )


@router.delete("/pm/projects/<project_id>/members/<user_id>")
def remove_member(project_id: str, user_id: str) -> tuple[dict[str, Any], int]:
    auth = _auth_pm(project_id)
    deps.projects_repo().remove_member(
        project_id=project_id,
        user_id=user_id,
        removed_by_id=auth.user_id,
        removed_by_role=Role.PM,
        request_id=_request_id(),
    )
    return {}, 204


def _ensure_cognito_user(email: str, group: Role) -> str:
    import os

    cognito = deps.cognito_client()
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


# --------------------------------------------------------------------- epics


@router.post("/pm/projects/<project_id>/epics")
def create_epic(project_id: str) -> tuple[dict[str, Any], int]:
    auth = _auth_pm(project_id)
    body = _body()
    title = str(body.get("title", "")).strip()
    if not title:
        raise ProblemError(400, "An epic title is required.")
    epic = deps.projects_repo().create_epic(
        project_id=project_id,
        title=title,
        description=str(body.get("description", "")),
        target_date=body.get("targetDate"),
        owner_id=body.get("ownerId"),
        actor_id=auth.user_id,
        request_id=_request_id(),
    )
    return {"epicId": epic["epicId"], "title": epic["title"], "version": 1}, 201


@router.patch("/pm/projects/<project_id>/epics/<epic_id>")
def update_epic(project_id: str, epic_id: str) -> dict[str, Any]:
    auth = _auth_pm(project_id)
    body = _body()
    version = _expected_version(body)
    allowed = {"title", "description", "status", "targetDate", "ownerId"}
    sets = {k: v for k, v in body.items() if k in allowed}
    if not sets:
        raise ProblemError(400, f"Nothing to update; allowed fields: {sorted(allowed)}.")
    epic = deps.projects_repo().get_epic(project_id, epic_id)
    if epic is None:
        raise ProblemError(404, "Epic not found.")
    deps.projects_repo().update_epic(
        project_id=project_id,
        epic_id=epic_id,
        sets=sets,
        expected_version=version,
        actor_id=auth.user_id,
        before={k: epic.get(k) for k in sets},
        request_id=_request_id(),
    )
    return {"epicId": epic_id, "version": version + 1}


# -------------------------------------------------------------- requirements


@router.get("/pm/projects/<project_id>/requirements")
def requirements_inbox(project_id: str) -> dict[str, Any]:
    _auth_pm(project_id)
    params = router.current_event.query_string_parameters or {}
    status = params.get("status")
    repo = deps.requirements_repo()
    if status:
        reqs = repo.list_by_status(project_id, status)
    else:
        inbox = repo.list_by_status(
            project_id, RequirementStatus.SUBMITTED.value
        ) + repo.list_by_status(project_id, RequirementStatus.IN_REVIEW.value)
        reqs = sorted(inbox, key=lambda r: str(r.get("GSI1SK")))  # oldest first
    return {"requirements": [_req_out(r) for r in reqs]}


@router.post("/pm/projects/<project_id>/requirements")
def pm_draft_requirement(project_id: str) -> tuple[dict[str, Any], int]:
    """PM drafts on the business's behalf; a source is required (§9.2)."""
    auth = _auth_pm(project_id)
    body = _body()
    source_ids = list(body.get("sourceIds") or [])
    deps.sources_repo().ensure_exist(project_id, source_ids)
    project = deps.projects_repo().get_project(project_id) or {}
    req: dict[str, Any] | None = None
    for _ in range(10):  # counter keys skip over hardcoded/seeded keys
        number = deps.projects_repo().next_counter(project_id, "reqCounter")
        req_key = f"{project.get('key', 'X')}-R{number}"
        try:
            req = deps.requirements_repo().create(
                project_id=project_id,
                req_key=req_key,
                title=str(body.get("title", "")),
                description=str(body.get("description", "")),
                proposed_priority=_priority_or_none(body.get("proposedPriority")),
                source_ids=source_ids,
                author_id=auth.user_id,
                author_role=Role.PM,
                business_owner_id=body.get("businessOwnerId"),
                submit_now=bool(body.get("submit", True)),
                request_id=_request_id(),
            )
            break
        except ProblemError as error:
            if error.status == 409 and "already exists" in (error.detail or ""):
                continue
            raise
    if req is None:
        raise ProblemError(500, "Could not allocate a requirement key.")
    return _req_out(req), 201


@router.patch("/pm/projects/<project_id>/requirements/<req_key>")
def refine_requirement(project_id: str, req_key: str) -> dict[str, Any]:
    """Refine while IN_REVIEW (§4 row 4)."""
    auth = _auth_pm(project_id)
    body = _body()
    version = _expected_version(body)
    req = deps.requirements_repo().require(project_id, req_key)
    if req["status"] != RequirementStatus.IN_REVIEW.value:
        raise ProblemError(409, "The PM edits a requirement only while it is IN_REVIEW.")
    allowed = {
        "title",
        "description",
        "acceptanceCriteria",
        "priority",
        "epicId",
        "sourceIds",
        "businessOwnerId",
    }
    sets = {k: v for k, v in body.items() if k in allowed}
    if "priority" in sets:
        sets["priority"] = _priority_or_none(sets["priority"])
    if "sourceIds" in sets:
        deps.sources_repo().ensure_exist(project_id, list(sets["sourceIds"]))
    if sets.get("epicId"):
        if deps.projects_repo().get_epic(project_id, sets["epicId"]) is None:
            raise ProblemError(400, "Unknown epic.")
        sets["GSI2PK"] = f"EPIC#{sets['epicId']}"
        sets["GSI2SK"] = f"REQ#{req_key}"
    if not sets:
        raise ProblemError(400, f"Nothing to update; allowed fields: {sorted(allowed)}.")
    deps.requirements_repo().update_fields(
        project_id=project_id,
        req_key=req_key,
        sets=sets,
        expected_version=version,
        actor_id=auth.user_id,
        actor_role=Role.PM,
        before={k: req.get(k) for k in sets if not k.startswith("GSI")},
        request_id=_request_id(),
    )
    return {"reqKey": req_key, "version": version + 1}


@router.post("/pm/projects/<project_id>/requirements/<req_key>/transition")
def requirement_transition(project_id: str, req_key: str) -> dict[str, Any]:
    auth = _auth_pm(project_id)
    body = _body()
    action = str(body.get("action", ""))
    if action not in ("start_review", "send_for_validation", "reject", "mark_shipped"):
        raise ProblemError(
            400,
            "action must be start_review, send_for_validation, reject or mark_shipped.",
        )
    req = deps.requirements_repo().transition(
        project_id=project_id,
        req_key=req_key,
        action=action,
        actor_id=auth.user_id,
        actor_role=Role.PM,
        expected_version=body.get("expectedVersion"),
        reason=body.get("reason"),
        note=body.get("note"),
        request_id=_request_id(),
    )
    return _req_out(req)


@router.post("/pm/projects/<project_id>/requirements/<req_key>/verbal-validation")
def record_verbal_validation(project_id: str, req_key: str) -> dict[str, Any]:
    """§5.2: PM records who validated, when, where, a note; APPROVED (VERBAL)."""
    auth = _auth_pm(project_id)
    body = _body()
    who = str(body.get("who", "")).strip()
    where = str(body.get("where", "")).strip()
    if not who or not where:
        raise ProblemError(400, "who and where are required for a verbal validation.")
    req = deps.requirements_repo().transition(
        project_id=project_id,
        req_key=req_key,
        action="approve",
        actor_id=auth.user_id,
        actor_role=Role.PM,
        expected_version=body.get("expectedVersion"),
        validation_method="VERBAL",
        verbal={
            "who": who,
            "where": where,
            "when": body.get("when"),
            "note": body.get("note"),
            "sourceId": body.get("sourceId"),
            "businessUserId": body.get("businessUserId"),
        },
        request_id=_request_id(),
    )
    return _req_out(req)


@router.post("/pm/projects/<project_id>/requirements/<req_key>/change-requests")
def pm_change_request(project_id: str, req_key: str) -> tuple[dict[str, Any], int]:
    auth = _auth_pm(project_id)
    body = _body()
    cr = deps.requirements_repo().create_change_request(
        project_id=project_id,
        req_key=req_key,
        description=str(body.get("description", "")),
        reason=str(body.get("reason", "")),
        requested_by=auth.user_id,
        requester_role=Role.PM,
        request_id=_request_id(),
    )
    return {"crId": cr["crId"], "reqKey": req_key}, 201


def _req_out(req: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in req.items()
        if k not in ("PK", "SK", "GSI1PK", "GSI1SK", "GSI2PK", "GSI2SK")
    }


def _priority_or_none(value: Any) -> str | None:
    if value in (None, ""):
        return None
    raw = str(value).upper()
    if raw not in {p.value for p in Priority}:
        raise ProblemError(400, "priority must be MUST, SHOULD, COULD or WONT.")
    return raw


# --------------------------------------------------------------------- tasks


@router.post("/pm/projects/<project_id>/tasks")
def create_task(project_id: str) -> tuple[dict[str, Any], int]:
    auth = _auth_pm(project_id)
    body = _body()
    type_raw = str(body.get("type", "")).upper()
    if type_raw not in {t.value for t in TaskType}:
        raise ProblemError(400, "type must be FEATURE, SUBTASK, BUG or CHORE.")
    requirement_keys = list(body.get("requirementKeys") or [])
    for key in requirement_keys:
        deps.requirements_repo().require(project_id, key)
    parent_key = body.get("parentKey")
    if parent_key:
        deps.tasks_repo().require(project_id, parent_key)
    epic_id = body.get("epicId")
    if epic_id and deps.projects_repo().get_epic(project_id, epic_id) is None:
        raise ProblemError(400, "Unknown epic.")
    project = deps.projects_repo().get_project(project_id) or {}
    number = deps.projects_repo().next_counter(project_id, "taskCounter")
    task_key = f"{project.get('key', 'X')}-{number}"
    task = deps.tasks_repo().create(
        project_id=project_id,
        task_key=task_key,
        task_type=TaskType(type_raw),
        title=str(body.get("title", "")),
        description=str(body.get("description", "")),
        parent_key=parent_key,
        epic_id=epic_id,
        requirement_keys=requirement_keys,
        assignee_id=body.get("assigneeId"),
        priority=body.get("priority"),
        estimate=body.get("estimate"),
        due_date=body.get("dueDate"),
        actor_id=auth.user_id,
        actor_role=Role.PM,
        request_id=_request_id(),
    )
    return {"taskKey": task["taskKey"], "status": task["status"], "version": 1}, 201


@router.patch("/pm/projects/<project_id>/tasks/<task_key>")
def update_task(project_id: str, task_key: str) -> dict[str, Any]:
    """Assign, set priority/estimate, link requirements/epic (§9.2)."""
    auth = _auth_pm(project_id)
    body = _body()
    version = _expected_version(body)
    allowed = {
        "title",
        "description",
        "assigneeId",
        "priority",
        "estimate",
        "epicId",
        "requirementKeys",
    }
    sets = {k: v for k, v in body.items() if k in allowed}
    if not sets:
        raise ProblemError(400, f"Nothing to update; allowed fields: {sorted(allowed)}.")
    if "requirementKeys" in sets:
        for key in list(sets["requirementKeys"]):
            deps.requirements_repo().require(project_id, key)
    task = deps.tasks_repo().require(project_id, task_key)
    from moche_common.constants import ActivityType

    activity_type = (
        ActivityType.TASK_ASSIGNED
        if "assigneeId" in sets
        else (
            ActivityType.TASK_REQUIREMENT_LINKS_CHANGED
            if "requirementKeys" in sets
            else ActivityType.TASK_ASSIGNED
        )
    )
    deps.tasks_repo().update_fields(
        project_id=project_id,
        task_key=task_key,
        sets=sets,
        expected_version=version,
        actor_id=auth.user_id,
        actor_role=Role.PM,
        activity_type=activity_type,
        summary=f"Updated {task_key} ({', '.join(sorted(sets))}).",
        before={k: task.get(k) for k in sets},
        request_id=_request_id(),
    )
    return {"taskKey": task_key, "version": version + 1}


@router.post("/pm/projects/<project_id>/tasks/<task_key>/due-date")
def change_due_date(project_id: str, task_key: str) -> dict[str, Any]:
    auth = _auth_pm(project_id)
    body = _body()
    version = _expected_version(body)
    deps.tasks_repo().change_due_date(
        project_id=project_id,
        task_key=task_key,
        new_due_date=str(body.get("dueDate", "")),
        reason=str(body.get("reason", "")),
        actor_id=auth.user_id,
        expected_version=version,
        request_id=_request_id(),
    )
    return {"taskKey": task_key, "version": version + 1}


@router.post("/pm/projects/<project_id>/tasks/<task_key>/override")
def override_status(project_id: str, task_key: str) -> dict[str, Any]:
    auth = _auth_pm(project_id)
    body = _body()
    target_raw = str(body.get("toStatus", "")).upper()
    if target_raw not in {s.value for s in TaskStatus}:
        raise ProblemError(400, "toStatus must be a valid task status.")
    snapshot = _snapshot(project_id)
    task = deps.tasks_repo().require(project_id, task_key)
    updated, warnings = deps.tasks_repo().transition(
        project_id=project_id,
        task_key=task_key,
        target=TaskStatus(target_raw),
        actor_id=auth.user_id,
        actor_role=Role.PM,
        traces_to_approved=task_traces_to_approved(task, snapshot),
        is_override=True,
        reason=body.get("reason"),
        expected_version=body.get("expectedVersion"),
        request_id=_request_id(),
    )
    _sync_requirement_on_task_change(project_id, updated)
    return {"taskKey": task_key, "status": updated["status"], "warnings": warnings}


def _sync_requirement_on_task_change(project_id: str, task: dict[str, Any]) -> None:
    """APPROVED → IN_DEVELOPMENT when the first linked task starts (§5.2)."""
    if task.get("status") != TaskStatus.IN_PROGRESS.value:
        return
    keys = list(task.get("requirementKeys") or [])
    if not keys and task.get("parentKey"):
        parent = deps.tasks_repo().get(project_id, task["parentKey"])
        if parent:
            keys = list(parent.get("requirementKeys") or [])
    for key in keys:
        req = deps.requirements_repo().get(project_id, key)
        if req and req["status"] == RequirementStatus.APPROVED.value:
            deps.requirements_repo().transition(
                project_id=project_id,
                req_key=key,
                action="start_development",
                actor_id="system",
                actor_role=None,
                actor_type=ActorType.SYSTEM,
                request_id=_request_id(),
            )


# --------------------------------------------------------- portfolio & views


@router.get("/pm/portfolio")
def portfolio() -> dict[str, Any]:
    auth = _auth_pm()
    projects = deps.projects_repo().list_projects_for_user(auth.user_id)
    out = []
    for p in projects:
        snapshot = _snapshot(p["projectId"])
        statuses: dict[str, int] = {}
        for t in snapshot.tasks:
            statuses[t["status"]] = statuses.get(t["status"], 0) + 1
        out.append(
            {
                **p,
                "rag": project_rag(snapshot),
                "taskCounts": statuses,
                "openFlags": len(health_list(snapshot)),
                "requirementCount": len(snapshot.requirements),
            }
        )
    return {"projects": out}


@router.get("/pm/projects/<project_id>/people/<user_id>")
def person_drilldown(project_id: str, user_id: str) -> dict[str, Any]:
    _auth_pm(project_id)
    snapshot = _snapshot(project_id)
    member = deps.projects_repo().get_member(project_id, user_id)
    if member is None:
        raise ProblemError(404, "That user is not a member of this project.")
    open_tasks = [
        t
        for t in snapshot.tasks
        if t.get("assigneeId") == user_id and t["status"] not in ("DONE", "CANCELLED")
    ]
    recent = deps.activities_repo().list_actor(user_id, limit=25)
    recent = [a for a in recent if str(a.get("PK")) == f"PROJECT#{project_id}"]
    return {
        "member": {
            "userId": user_id,
            "email": member.get("email"),
            "name": member.get("name"),
            "projectRole": member.get("projectRole"),
        },
        "openTasks": [
            {
                "taskKey": t["taskKey"],
                "title": t.get("title"),
                "status": t["status"],
                "dueDate": t.get("dueDate"),
                "flags": t.get("flags", []),
            }
            for t in open_tasks
        ],
        "recentActivity": [
            {"type": a.get("type"), "summary": a.get("summary"), "at": a.get("createdAt")}
            for a in recent
        ],
    }


@router.get("/pm/projects/<project_id>/health")
def project_health(project_id: str) -> dict[str, Any]:
    _auth_pm(project_id)
    snapshot = _snapshot(project_id)
    return {"rag": project_rag(snapshot), "flags": health_list(snapshot)}


@router.get("/pm/projects/<project_id>/governance")
def governance(project_id: str) -> dict[str, Any]:
    _auth_pm(project_id)
    snapshot = _snapshot(project_id)
    recent, _ = deps.activities_repo().list_project(project_id, limit=200)
    return governance_queue(snapshot, deps.requirements_repo(), deps.reports_repo(), recent)


@router.get("/pm/projects/<project_id>/traceability")
def project_traceability(project_id: str) -> dict[str, Any]:
    _auth_pm(project_id)
    snapshot = _snapshot(project_id)
    return {"requirements": traceability(snapshot, deps.requirements_repo())}


# ------------------------------------------------------------------- reports


@router.post("/pm/projects/<project_id>/reports")
def draft_report(project_id: str) -> tuple[dict[str, Any], int]:
    auth = _auth_pm(project_id)
    body = _body()
    snapshot = _snapshot(project_id)
    content = body.get("content") or build_report_content(snapshot)
    period_start = str(body.get("periodStart") or snapshot.now.date().isoformat())
    period_end = str(body.get("periodEnd") or snapshot.now.date().isoformat())
    report = deps.reports_repo().draft(
        project_id=project_id,
        report_type=ReportType(str(body.get("type", "ON_DEMAND")).upper()),
        period_start=period_start,
        period_end=period_end,
        content=content,
        generated_by=auth.user_id,
        actor_type=ActorType.USER,
        supersedes=body.get("supersedes"),
        request_id=_request_id(),
    )
    return {
        "reportId": report["reportId"],
        "status": report["status"],
        "content": report["content"],
        "version": 1,
    }, 201


@router.patch("/pm/projects/<project_id>/reports/<report_id>")
def edit_report(project_id: str, report_id: str) -> dict[str, Any]:
    auth = _auth_pm(project_id)
    body = _body()
    version = _expected_version(body)
    content = body.get("content")
    if not isinstance(content, dict):
        raise ProblemError(400, "content (object) is required.")
    deps.reports_repo().update_draft(
        project_id=project_id,
        report_id=report_id,
        content=content,
        expected_version=version,
        actor_id=auth.user_id,
        request_id=_request_id(),
    )
    return {"reportId": report_id, "version": version + 1}


@router.post("/pm/projects/<project_id>/reports/<report_id>/publish")
def publish_report(project_id: str, report_id: str) -> dict[str, Any]:
    auth = _auth_pm(project_id)
    body = _body()
    version = _expected_version(body)
    deps.reports_repo().publish(
        project_id=project_id,
        report_id=report_id,
        expected_version=version,
        actor_id=auth.user_id,
        request_id=_request_id(),
    )
    return {"reportId": report_id, "status": "PUBLISHED"}


@router.get("/pm/projects/<project_id>/reports")
def list_reports(project_id: str) -> dict[str, Any]:
    _auth_pm(project_id)
    repo = deps.reports_repo()
    drafts = repo.list_by_status(project_id, "DRAFT")
    published = repo.list_by_status(project_id, "PUBLISHED")

    def out(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "reportId": r["reportId"],
            "type": r.get("type"),
            "status": r["status"],
            "periodStart": r.get("periodStart"),
            "periodEnd": r.get("periodEnd"),
            "content": r.get("content"),
            "publishedAt": r.get("publishedAt"),
            "version": int(r.get("version", 1)),
        }

    return {"reports": [out(r) for r in [*drafts, *published]]}


# JSON import kept for symmetry with other modules (unused helpers pruned).
_ = json
