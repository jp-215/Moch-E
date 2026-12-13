"""dev-api Lambda: /dev/* routes (§9.2). Developers act on their own tasks;
PMs may act on any task. Rules per §5.3 live in moche_common.rules_tasks.
"""

import json
import os
from functools import cache
from typing import Any

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.event_handler import (
    APIGatewayRestResolver,
    CORSConfig,
    Response,
)
from aws_lambda_powertools.utilities.typing import LambdaContext
from moche_common.auth import AuthContext, auth_from_event, require_group
from moche_common.constants import (
    ActorType,
    BlockerNeededFrom,
    RequirementStatus,
    Role,
    TaskStatus,
    TaskType,
)
from moche_common.insights import gather_snapshot, task_traces_to_approved
from moche_common.problems import PROBLEM_CONTENT_TYPE, ProblemError
from moche_common.repo_activities import ActivitiesRepository
from moche_common.repo_requirements import RequirementsRepository
from moche_common.repo_tasks import TasksRepository
from moche_common.repositories import ProjectsRepository

logger = Logger(service="dev-api")
tracer = Tracer(service="dev-api")

cors = CORSConfig(
    allow_origin=os.environ.get("CORS_ORIGIN", "http://localhost:5173"),
    extra_origins=[o for o in os.environ.get("CORS_EXTRA_ORIGINS", "").split(",") if o],
    allow_headers=["Authorization"],
    max_age=300,
)
app = APIGatewayRestResolver(cors=cors)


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
        "activities": ActivitiesRepository(db, activities_table),
    }


def tasks_repo() -> TasksRepository:
    repo: TasksRepository = repos()["tasks"]
    return repo


def requirements_repo() -> RequirementsRepository:
    repo: RequirementsRepository = repos()["requirements"]
    return repo


def projects_repo() -> ProjectsRepository:
    repo: ProjectsRepository = repos()["projects"]
    return repo


def activities_repo() -> ActivitiesRepository:
    repo: ActivitiesRepository = repos()["activities"]
    return repo


def _auth_member(project_id: str) -> AuthContext:
    auth = auth_from_event(app.current_event.raw_event)
    require_group(auth, Role.DEVELOPER, Role.PM)
    if projects_repo().get_project(project_id) is None:
        raise ProblemError(404, "Project not found.")
    if projects_repo().get_member(project_id, auth.user_id) is None:
        raise ProblemError(403, "You are not a member of this project.")
    return auth


def _role_of(auth: AuthContext) -> Role:
    return Role.PM if Role.PM in auth.groups else Role.DEVELOPER


def _body() -> dict[str, Any]:
    return dict(app.current_event.json_body or {})


def _request_id() -> str:
    return str(app.current_event.request_context.request_id)


def _task_out(task: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in task.items() if not k.startswith("GSI") and k not in ("PK", "SK")}


def _require_own_or_pm(auth: AuthContext, task: dict[str, Any]) -> None:
    if Role.PM in auth.groups:
        return
    if task.get("assigneeId") != auth.user_id:
        raise ProblemError(403, "Developers act on their own tasks only (§4).")


@app.exception_handler(ProblemError)  # type: ignore[untyped-decorator]
def handle_problem(error: ProblemError) -> Response[str]:
    return Response(
        status_code=error.status,
        content_type=PROBLEM_CONTENT_TYPE,
        body=json.dumps(error.to_dict()),
    )


@app.get("/dev/tasks")
def my_tasks() -> dict[str, Any]:
    auth = auth_from_event(app.current_event.raw_event)
    require_group(auth, Role.DEVELOPER, Role.PM)
    params = app.current_event.query_string_parameters or {}
    tasks = tasks_repo().list_for_assignee(auth.user_id, params.get("status"))
    if params.get("projectId"):
        tasks = [t for t in tasks if t["PK"] == f"PROJECT#{params['projectId']}"]
    out = []
    for t in tasks:
        row = _task_out(t)
        row["projectId"] = str(t["PK"]).removeprefix("PROJECT#")
        out.append(row)
    return {"tasks": out, "cursor": None}


@app.get("/dev/projects/<project_id>/board")
def board(project_id: str) -> dict[str, Any]:
    auth = _auth_member(project_id)
    _ = auth
    params = app.current_event.query_string_parameters or {}
    snapshot = gather_snapshot(projects_repo(), requirements_repo(), tasks_repo(), project_id)
    tasks = snapshot.tasks
    if params.get("epicId"):
        tasks = [t for t in tasks if t.get("epicId") == params["epicId"]]
    if params.get("assigneeId"):
        tasks = [t for t in tasks if t.get("assigneeId") == params["assigneeId"]]
    if params.get("type"):
        tasks = [t for t in tasks if t.get("type") == params["type"].upper()]
    columns: dict[str, list[dict[str, Any]]] = {s.value: [] for s in TaskStatus}
    for t in tasks:
        columns[t["status"]].append(
            {
                "taskKey": t["taskKey"],
                "type": t.get("type"),
                "title": t.get("title"),
                "assigneeId": t.get("assigneeId"),
                "dueDate": t.get("dueDate"),
                "flags": t.get("flags", []),
                "scopeChangePending": t.get("scopeChangePending", False),
                "version": int(t.get("version", 1)),
            }
        )
    return {"columns": columns}


@app.get("/dev/projects/<project_id>/tasks/<task_key>")
def task_detail(project_id: str, task_key: str) -> dict[str, Any]:
    _auth_member(project_id)
    task = tasks_repo().require(project_id, task_key)
    updates = tasks_repo().list_children(project_id, task_key, "UPD")
    blockers = tasks_repo().list_children(project_id, task_key, "BLK")
    timeline = activities_repo().list_entity("TASK", task_key, limit=100)
    timeline = [a for a in timeline if str(a.get("PK")) == f"PROJECT#{project_id}"]

    # The approved requirement + acceptance criteria (direct or via parent).
    req_keys = list(task.get("requirementKeys") or [])
    if not req_keys and task.get("parentKey"):
        parent = tasks_repo().get(project_id, task["parentKey"])
        if parent:
            req_keys = list(parent.get("requirementKeys") or [])
    requirements = []
    for key in req_keys:
        req = requirements_repo().get(project_id, key)
        if not req:
            continue
        approved_version = int(req.get("approvedVersion", 0))
        snapshot_item = None
        if approved_version:
            versions = requirements_repo().list_children(project_id, key, "V")
            snapshot_item = next(
                (v for v in versions if int(v.get("versionNumber", 0)) == approved_version),
                None,
            )
        requirements.append(
            {
                "reqKey": key,
                "status": req["status"],
                "changePending": req.get("changePending", False),
                "approvedVersion": approved_version,
                "title": (snapshot_item or req).get("title"),
                "acceptanceCriteria": (snapshot_item or req).get("acceptanceCriteria", []),
            }
        )

    return {
        "task": _task_out(task),
        "requirements": requirements,
        "updates": [
            {
                "authorId": u.get("authorId"),
                "text": u.get("text"),
                "percentComplete": u.get("percentComplete"),
                "nextSteps": u.get("nextSteps"),
                "risks": u.get("risks"),
                "createdAt": u.get("createdAt"),
            }
            for u in sorted(updates, key=lambda u: str(u["SK"]), reverse=True)
        ],
        "blockers": [
            {
                "blockerId": b.get("blockerId"),
                "description": b.get("description"),
                "severity": b.get("severity"),
                "neededFrom": b.get("neededFrom"),
                "raisedBy": b.get("raisedBy"),
                "raisedAt": b.get("raisedAt"),
                "resolvedAt": b.get("resolvedAt"),
                "resolution": b.get("resolution"),
            }
            for b in blockers
        ],
        "timeline": [
            {"type": a.get("type"), "summary": a.get("summary"), "at": a.get("createdAt")}
            for a in timeline
        ],
    }


@app.post("/dev/projects/<project_id>/tasks")
def create_subtask(project_id: str) -> Response[str]:
    """A developer creates a subtask under a feature assigned to them (§4)."""
    auth = _auth_member(project_id)
    body = _body()
    parent_key = str(body.get("parentKey", ""))
    if not parent_key:
        raise ProblemError(400, "parentKey (the feature) is required.")
    parent = tasks_repo().require(project_id, parent_key)
    if parent.get("type") != TaskType.FEATURE.value:
        raise ProblemError(400, "Subtasks are created under features.")
    if Role.PM not in auth.groups and parent.get("assigneeId") != auth.user_id:
        raise ProblemError(
            403, "Developers create subtasks only under features assigned to them (§4)."
        )
    project = projects_repo().get_project(project_id) or {}
    number = projects_repo().next_counter(project_id, "taskCounter")
    task_key = f"{project.get('key', 'X')}-{number}"
    task = tasks_repo().create(
        project_id=project_id,
        task_key=task_key,
        task_type=TaskType.SUBTASK,
        title=str(body.get("title", "")),
        description=str(body.get("description", "")),
        parent_key=parent_key,
        epic_id=parent.get("epicId"),
        requirement_keys=list(body.get("requirementKeys") or []),
        assignee_id=body.get("assigneeId") or auth.user_id,
        priority=body.get("priority"),
        estimate=body.get("estimate"),
        due_date=body.get("dueDate"),
        actor_id=auth.user_id,
        actor_role=_role_of(auth),
        request_id=_request_id(),
    )
    return Response(
        status_code=201,
        content_type="application/json",
        body=json.dumps({"taskKey": task["taskKey"], "status": task["status"], "version": 1}),
    )


@app.post("/dev/projects/<project_id>/tasks/<task_key>/transition")
def transition(project_id: str, task_key: str) -> dict[str, Any]:
    auth = _auth_member(project_id)
    body = _body()
    target_raw = str(body.get("toStatus", "")).upper()
    if target_raw not in {s.value for s in TaskStatus}:
        raise ProblemError(400, "toStatus must be a valid task status.")
    task = tasks_repo().require(project_id, task_key)
    _require_own_or_pm(auth, task)
    snapshot = gather_snapshot(projects_repo(), requirements_repo(), tasks_repo(), project_id)
    updated, warnings = tasks_repo().transition(
        project_id=project_id,
        task_key=task_key,
        target=TaskStatus(target_raw),
        actor_id=auth.user_id,
        actor_role=_role_of(auth),
        traces_to_approved=task_traces_to_approved(task, snapshot),
        is_override=False,
        reason=body.get("reason"),
        expected_version=body.get("expectedVersion"),
        request_id=_request_id(),
    )
    _sync_requirement_on_start(project_id, updated)
    return {"taskKey": task_key, "status": updated["status"], "warnings": warnings}


def _sync_requirement_on_start(project_id: str, task: dict[str, Any]) -> None:
    """APPROVED → IN_DEVELOPMENT when the first linked task starts (§5.2)."""
    if task.get("status") != TaskStatus.IN_PROGRESS.value:
        return
    keys = list(task.get("requirementKeys") or [])
    if not keys and task.get("parentKey"):
        parent = tasks_repo().get(project_id, task["parentKey"])
        if parent:
            keys = list(parent.get("requirementKeys") or [])
    for key in keys:
        req = requirements_repo().get(project_id, key)
        if req and req["status"] == RequirementStatus.APPROVED.value:
            requirements_repo().transition(
                project_id=project_id,
                req_key=key,
                action="start_development",
                actor_id="system",
                actor_role=None,
                actor_type=ActorType.SYSTEM,
                request_id=_request_id(),
            )


@app.post("/dev/projects/<project_id>/tasks/<task_key>/updates")
def post_update(project_id: str, task_key: str) -> Response[str]:
    auth = _auth_member(project_id)
    task = tasks_repo().require(project_id, task_key)
    _require_own_or_pm(auth, task)
    body = _body()
    update = tasks_repo().post_update(
        project_id=project_id,
        task_key=task_key,
        text=str(body.get("text", "")),
        percent_complete=body.get("percentComplete"),
        next_steps=body.get("nextSteps"),
        risks=body.get("risks"),
        author_id=auth.user_id,
        author_role=_role_of(auth),
        request_id=_request_id(),
    )
    return Response(
        status_code=201,
        content_type="application/json",
        body=json.dumps({"createdAt": update["createdAt"]}),
    )


@app.post("/dev/projects/<project_id>/tasks/<task_key>/blockers")
def raise_blocker(project_id: str, task_key: str) -> Response[str]:
    auth = _auth_member(project_id)
    task = tasks_repo().require(project_id, task_key)
    _require_own_or_pm(auth, task)
    body = _body()
    needed_raw = str(body.get("neededFrom", "")).upper()
    if needed_raw not in {n.value for n in BlockerNeededFrom}:
        raise ProblemError(400, "neededFrom must be PM, BUSINESS, EXTERNAL or DEV.")
    blocker = tasks_repo().raise_blocker(
        project_id=project_id,
        task_key=task_key,
        description=str(body.get("description", "")),
        severity=str(body.get("severity", "MEDIUM")).upper(),
        needed_from=BlockerNeededFrom(needed_raw),
        raised_by=auth.user_id,
        raised_by_role=_role_of(auth),
        request_id=_request_id(),
    )
    return Response(
        status_code=201,
        content_type="application/json",
        body=json.dumps({"blockerId": blocker["blockerId"], "taskKey": task_key}),
    )


@app.post("/dev/projects/<project_id>/tasks/<task_key>/blockers/<blocker_id>/resolve")
def resolve_blocker(project_id: str, task_key: str, blocker_id: str) -> dict[str, Any]:
    auth = _auth_member(project_id)
    blockers = tasks_repo().list_children(project_id, task_key, "BLK")
    target = next((b for b in blockers if b.get("blockerId") == blocker_id), None)
    if target is None:
        raise ProblemError(404, "Blocker not found.")
    # §4 row 17: PM, or the developer who raised it.
    if Role.PM not in auth.groups and target.get("raisedBy") != auth.user_id:
        raise ProblemError(403, "Developers resolve blockers they raised (§4).")
    body = _body()
    resolved = tasks_repo().resolve_blocker(
        project_id=project_id,
        task_key=task_key,
        blocker_id=blocker_id,
        resolution=str(body.get("resolution", "")).strip() or "Resolved.",
        resolved_by=auth.user_id,
        resolved_by_role=_role_of(auth),
        request_id=_request_id(),
    )
    return {"blockerId": blocker_id, "resolvedAt": resolved["resolvedAt"]}


@app.post("/dev/projects/<project_id>/tasks/<task_key>/links")
def add_link(project_id: str, task_key: str) -> Response[str]:
    auth = _auth_member(project_id)
    task = tasks_repo().require(project_id, task_key)
    _require_own_or_pm(auth, task)
    body = _body()
    kind = str(body.get("kind", "")).lower()
    if kind not in ("pr", "branch", "issue"):
        raise ProblemError(400, "kind must be pr, branch or issue.")
    link: dict[str, Any] = {"url": body.get("url"), "name": body.get("name")}
    if kind == "pr":
        link.update(
            {
                "title": body.get("title"),
                "openedAt": body.get("openedAt"),
                "mergedAt": None,
                "state": "open",
            }
        )
    tasks_repo().add_link(
        project_id=project_id,
        task_key=task_key,
        kind={"pr": "prs", "branch": "branches", "issue": "issues"}[kind],
        link={k: v for k, v in link.items() if v is not None},
        actor_id=auth.user_id,
        actor_role=_role_of(auth),
        request_id=_request_id(),
    )
    return Response(status_code=201, content_type="application/json", body=json.dumps({"ok": True}))


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler
def lambda_handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return app.resolve(event, context)
