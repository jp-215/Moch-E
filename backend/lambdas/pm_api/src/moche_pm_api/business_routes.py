"""Business routes (§9.2): BUSINESS group + project membership."""

from typing import Any

from aws_lambda_powertools.event_handler.api_gateway import Router
from moche_common.constants import Priority, RequirementStatus, Role
from moche_common.problems import ProblemError

from moche_pm_api import deps

router = Router()  # type: ignore[no-untyped-call]


def _auth_biz(project_id: str) -> Any:
    auth = deps.auth_of(router.current_event.raw_event)
    deps.require_role_member(auth, project_id, Role.BUSINESS)
    return auth


def _body() -> dict[str, Any]:
    return dict(router.current_event.json_body or {})


def _request_id() -> str:
    return str((router.current_event.raw_event.get("requestContext") or {}).get("requestId", ""))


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
        raise ProblemError(400, "proposedPriority must be MUST, SHOULD, COULD or WONT.")
    return raw


@router.post("/business/projects/<project_id>/requirements")
def create_requirement(project_id: str) -> tuple[dict[str, Any], int]:
    """Create a draft, optionally submitting straight away."""
    auth = _auth_biz(project_id)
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
                author_role=Role.BUSINESS,
                business_owner_id=auth.user_id,
                submit_now=bool(body.get("submit", False)),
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


@router.patch("/business/projects/<project_id>/requirements/<req_key>")
def edit_own_draft(project_id: str, req_key: str) -> dict[str, Any]:
    auth = _auth_biz(project_id)
    body = _body()
    try:
        version = int(body["expectedVersion"])
    except (KeyError, TypeError, ValueError):
        raise ProblemError(400, "expectedVersion is required for writes.") from None
    req = deps.requirements_repo().require(project_id, req_key)
    if req.get("authorId") != auth.user_id:
        raise ProblemError(403, "The business edits own drafts only (§4).")
    if req["status"] != RequirementStatus.DRAFT.value:
        raise ProblemError(409, "Only drafts can be edited; request a change instead.")
    allowed = {"title", "description", "proposedPriority", "sourceIds"}
    sets = {k: v for k, v in body.items() if k in allowed}
    if "proposedPriority" in sets:
        sets["proposedPriority"] = _priority_or_none(sets["proposedPriority"])
    if "sourceIds" in sets:
        deps.sources_repo().ensure_exist(project_id, list(sets["sourceIds"]))
    if not sets:
        raise ProblemError(400, f"Nothing to update; allowed fields: {sorted(allowed)}.")
    deps.requirements_repo().update_fields(
        project_id=project_id,
        req_key=req_key,
        sets=sets,
        expected_version=version,
        actor_id=auth.user_id,
        actor_role=Role.BUSINESS,
        before={k: req.get(k) for k in sets},
        request_id=_request_id(),
    )
    return {"reqKey": req_key, "version": version + 1}


@router.post("/business/projects/<project_id>/requirements/<req_key>/submit")
def submit_requirement(project_id: str, req_key: str) -> dict[str, Any]:
    auth = _auth_biz(project_id)
    body = _body()
    req = deps.requirements_repo().transition(
        project_id=project_id,
        req_key=req_key,
        action="submit",
        actor_id=auth.user_id,
        actor_role=Role.BUSINESS,
        expected_version=body.get("expectedVersion"),
        request_id=_request_id(),
    )
    return _req_out(req)


@router.post("/business/projects/<project_id>/requirements/<req_key>/withdraw")
def withdraw_requirement(project_id: str, req_key: str) -> dict[str, Any]:
    auth = _auth_biz(project_id)
    body = _body()
    req = deps.requirements_repo().transition(
        project_id=project_id,
        req_key=req_key,
        action="withdraw",
        actor_id=auth.user_id,
        actor_role=Role.BUSINESS,
        expected_version=body.get("expectedVersion"),
        request_id=_request_id(),
    )
    return _req_out(req)


@router.post("/business/projects/<project_id>/requirements/<req_key>/validation")
def validate_requirement(project_id: str, req_key: str) -> dict[str, Any]:
    """Approve, or request changes (§5.2)."""
    auth = _auth_biz(project_id)
    body = _body()
    decision = str(body.get("decision", "")).lower()
    if decision == "approve":
        req = deps.requirements_repo().transition(
            project_id=project_id,
            req_key=req_key,
            action="approve",
            actor_id=auth.user_id,
            actor_role=Role.BUSINESS,
            expected_version=body.get("expectedVersion"),
            note=body.get("note"),
            validation_method="IN_APP",
            request_id=_request_id(),
        )
    elif decision == "request_changes":
        req = deps.requirements_repo().transition(
            project_id=project_id,
            req_key=req_key,
            action="request_changes",
            actor_id=auth.user_id,
            actor_role=Role.BUSINESS,
            expected_version=body.get("expectedVersion"),
            note=body.get("note"),
            request_id=_request_id(),
        )
    else:
        raise ProblemError(400, "decision must be approve or request_changes.")
    return _req_out(req)


@router.post("/business/projects/<project_id>/requirements/<req_key>/confirm-verbal")
def confirm_verbal(project_id: str, req_key: str) -> dict[str, Any]:
    auth = _auth_biz(project_id)
    deps.requirements_repo().confirm_verbal(
        project_id=project_id,
        req_key=req_key,
        user_id=auth.user_id,
        request_id=_request_id(),
    )
    return {"reqKey": req_key, "confirmed": True}


@router.post("/business/projects/<project_id>/requirements/<req_key>/change-requests")
def business_change_request(project_id: str, req_key: str) -> tuple[dict[str, Any], int]:
    auth = _auth_biz(project_id)
    body = _body()
    cr = deps.requirements_repo().create_change_request(
        project_id=project_id,
        req_key=req_key,
        description=str(body.get("description", "")),
        reason=str(body.get("reason", "")),
        requested_by=auth.user_id,
        requester_role=Role.BUSINESS,
        request_id=_request_id(),
    )
    return {"crId": cr["crId"], "reqKey": req_key}, 201


@router.get("/business/projects/<project_id>/requirements")
def requirement_tracker(project_id: str) -> dict[str, Any]:
    """§6.2: every requirement the business submitted, with who it waits on."""
    auth = _auth_biz(project_id)
    reqs = deps.requirements_repo().list_all(project_id)
    waiting_on = {
        RequirementStatus.DRAFT.value: "you (submit it when ready)",
        RequirementStatus.SUBMITTED.value: "the PM (review)",
        RequirementStatus.IN_REVIEW.value: "the PM (refinement)",
        RequirementStatus.PENDING_VALIDATION.value: "you (validation)",
        RequirementStatus.APPROVED.value: "the development team (start)",
        RequirementStatus.IN_DEVELOPMENT.value: "the development team",
        RequirementStatus.SHIPPED.value: "no one — shipped",
        RequirementStatus.REJECTED.value: "no one — rejected",
        RequirementStatus.WITHDRAWN.value: "no one — withdrawn",
    }
    mine = [r for r in reqs if r.get("authorId") == auth.user_id or True]  # all visible
    return {
        "requirements": [
            {
                "reqKey": r["reqKey"],
                "title": r["title"],
                "status": r["status"],
                "changePending": r.get("changePending", False),
                "approvedVersion": r.get("approvedVersion", 0),
                "waitingOn": waiting_on.get(r["status"], ""),
                "updatedAt": r.get("updatedAt"),
                "mine": r.get("authorId") == auth.user_id,
                "version": int(r.get("version", 1)),
            }
            for r in sorted(mine, key=lambda r: str(r.get("updatedAt")), reverse=True)
        ]
    }


@router.get("/business/projects/<project_id>/reports")
def published_reports(project_id: str) -> dict[str, Any]:
    """The business never sees unpublished drafts (§5.4)."""
    auth = _auth_biz(project_id)
    reports = deps.reports_repo().list_by_status(project_id, "PUBLISHED")
    out = []
    for r in reports:
        acks = deps.reports_repo().list_acks(project_id, r["reportId"])
        out.append(
            {
                "reportId": r["reportId"],
                "type": r.get("type"),
                "periodStart": r.get("periodStart"),
                "periodEnd": r.get("periodEnd"),
                "publishedAt": r.get("publishedAt"),
                "content": r.get("content"),
                "supersedes": r.get("supersedes"),
                "acknowledgedByMe": any(a["userId"] == auth.user_id for a in acks),
            }
        )
    return {"reports": out}


@router.post("/business/projects/<project_id>/reports/<report_id>/acknowledge")
def acknowledge_report(project_id: str, report_id: str) -> dict[str, Any]:
    auth = _auth_biz(project_id)
    body = _body()
    deps.reports_repo().acknowledge(
        project_id=project_id,
        report_id=report_id,
        user_id=auth.user_id,
        comment=body.get("comment"),
        request_id=_request_id(),
    )
    return {"reportId": report_id, "acknowledged": True}
