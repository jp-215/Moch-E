"""Read-side views over the data model: rollups, RAG, business status (§6.2),
health (§6.1/§6.3), governance queue, traceability, pending actions, and the
deterministic status-report template (§5.4).

Everything here is computed from a `ProjectSnapshot`, so pm-api and the
event processor share one implementation.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from moche_common.constants import (
    EpicHealth,
    ReportStatus,
    RequirementStatus,
    Role,
    TaskStatus,
)
from moche_common.repo_reports import ReportsRepository
from moche_common.repo_requirements import RequirementsRepository
from moche_common.repo_tasks import TasksRepository
from moche_common.repositories import ProjectsRepository
from moche_common.rules_health import epic_health, slippage_days, task_flags
from moche_common.rules_requirements import approved_statuses

APPROVED = {s.value for s in approved_statuses()}
FLAG_SEVERITY = ["OVERDUE", "BLOCKED_TOO_LONG", "AT_RISK", "STALE", "PR_WAITING", "SLIPPED"]


@dataclass
class ProjectSnapshot:
    project: dict[str, Any]
    epics: list[dict[str, Any]]
    requirements: list[dict[str, Any]]
    tasks: list[dict[str, Any]]  # enriched: openBlockers, openPrs, flags, slippage
    members: list[dict[str, Any]] = field(default_factory=list)
    now: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def thresholds(self) -> dict[str, int]:
        raw = self.project.get("healthThresholds") or {}
        return {k: int(v) for k, v in raw.items()}


def gather_snapshot(
    projects: ProjectsRepository,
    requirements: RequirementsRepository,
    tasks: TasksRepository,
    project_id: str,
    *,
    now: datetime | None = None,
) -> ProjectSnapshot:
    now = now or datetime.now(UTC)
    project = projects.get_project(project_id) or {}
    epics = projects.list_epics(project_id)
    reqs = requirements.list_all(project_id)
    members = projects.list_members(project_id)

    items = tasks.list_project_items(project_id)
    top: dict[str, dict[str, Any]] = {}
    blockers: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        sk = str(item["SK"])
        parts = sk.split("#")
        if len(parts) == 2:
            top[parts[1]] = dict(item)
        elif len(parts) == 4 and parts[2] == "BLK":
            blockers.setdefault(parts[1], []).append(item)

    thresholds = {k: int(v) for k, v in (project.get("healthThresholds") or {}).items()}
    enriched: list[dict[str, Any]] = []
    for key, task in top.items():
        open_blockers = [b for b in blockers.get(key, []) if not b.get("resolvedAt")]
        prs = (task.get("links") or {}).get("prs") or []
        open_prs = [p for p in prs if not p.get("mergedAt") and p.get("state") != "closed"]
        task["openBlockers"] = open_blockers
        task["openPrs"] = open_prs
        task["slippageDays"] = slippage_days(task.get("dueDateHistory") or [])
        task["flags"] = [f.value for f in task_flags(task, now=now, thresholds=thresholds)]
        enriched.append(task)

    return ProjectSnapshot(
        project=project,
        epics=epics,
        requirements=reqs,
        tasks=enriched,
        members=members,
        now=now,
    )


def task_traces_to_approved(
    task: dict[str, Any],
    snapshot_or_reqs: "ProjectSnapshot | list[dict[str, Any]]",
    all_tasks: list[dict[str, Any]] | None = None,
) -> bool:
    """§5.3: a feature/subtask traces to an approved requirement directly or
    through its parent feature."""
    reqs = (
        snapshot_or_reqs.requirements
        if isinstance(snapshot_or_reqs, ProjectSnapshot)
        else snapshot_or_reqs
    )
    tasks = (
        snapshot_or_reqs.tasks if isinstance(snapshot_or_reqs, ProjectSnapshot) else all_tasks
    ) or []
    by_key = {r.get("reqKey"): r for r in reqs}

    def keys_of(t: dict[str, Any]) -> list[str]:
        return list(t.get("requirementKeys") or [])

    linked = keys_of(task)
    if not linked and task.get("parentKey"):
        parent = next((t for t in tasks if t.get("taskKey") == task["parentKey"]), None)
        if parent:
            linked = keys_of(parent)
    return any((by_key.get(k) or {}).get("status") in APPROVED for k in linked)


# ------------------------------------------------------------------ rollups


def epic_rollups(snapshot: ProjectSnapshot) -> list[dict[str, Any]]:
    out = []
    for epic in snapshot.epics:
        epic_tasks = [t for t in snapshot.tasks if t.get("epicId") == epic["epicId"]]
        counts: dict[str, int] = {}
        for t in epic_tasks:
            counts[t["status"]] = counts.get(t["status"], 0) + 1
        done = counts.get(TaskStatus.DONE.value, 0)
        total = len(epic_tasks) or 1
        open_due = sorted(
            t["dueDate"]
            for t in epic_tasks
            if t.get("dueDate") and t["status"] not in ("DONE", "CANCELLED")
        )
        out.append(
            {
                "epicId": epic["epicId"],
                "title": epic.get("title"),
                "targetDate": epic.get("targetDate"),
                "counts": counts,
                "percentDone": round(100 * done / total),
                "nextDueDate": open_due[0] if open_due else None,
                "health": epic_health(
                    epic_tasks, now=snapshot.now, thresholds=snapshot.thresholds
                ).value,
            }
        )
    return out


def project_rag(snapshot: ProjectSnapshot) -> str:
    rags = {r["health"] for r in epic_rollups(snapshot)}
    if EpicHealth.RED.value in rags:
        return EpicHealth.RED.value
    if EpicHealth.AMBER.value in rags:
        return EpicHealth.AMBER.value
    return EpicHealth.GREEN.value


# ----------------------------------------------------------- business view


def _requirement_target_and_health(
    req: dict[str, Any], snapshot: ProjectSnapshot
) -> dict[str, Any]:
    linked = [t for t in snapshot.tasks if req.get("reqKey") in (t.get("requirementKeys") or [])]
    # include subtasks under linked features
    feature_keys = {t["taskKey"] for t in linked}
    linked += [t for t in snapshot.tasks if t.get("parentKey") in feature_keys and t not in linked]
    dues = sorted(
        t["dueDate"]
        for t in linked
        if t.get("dueDate") and t["status"] not in ("DONE", "CANCELLED")
    )
    blockers = []
    for t in linked:
        for b in t.get("openBlockers", []):
            blockers.append(
                {
                    "taskKey": t["taskKey"],
                    "summary": b.get("description"),
                    "neededFrom": b.get("neededFrom"),
                }
            )
    return {
        "targetDate": dues[-1] if dues else None,
        "health": epic_health(linked, now=snapshot.now, thresholds=snapshot.thresholds).value
        if linked
        else EpicHealth.GREEN.value,
        "blockers": blockers,
        "taskKeys": [t["taskKey"] for t in linked],
    }


def business_status(snapshot: ProjectSnapshot) -> dict[str, Any]:
    """§6.2 epic status view, in plain-language buckets. No commit detail."""
    window = snapshot.now - timedelta(days=snapshot.thresholds.get("recentWindowDays", 14))
    epics_out = []
    for epic in snapshot.epics:
        reqs = [r for r in snapshot.requirements if r.get("epicId") == epic["epicId"]]
        shipped = [r for r in reqs if r["status"] == RequirementStatus.SHIPPED.value]
        in_progress = [r for r in reqs if r["status"] == RequirementStatus.IN_DEVELOPMENT.value]
        yet = [
            r
            for r in reqs
            if r["status"]
            in (
                RequirementStatus.APPROVED.value,
                RequirementStatus.SUBMITTED.value,
                RequirementStatus.IN_REVIEW.value,
                RequirementStatus.PENDING_VALIDATION.value,
            )
        ]
        epics_out.append(
            {
                "epicId": epic["epicId"],
                "title": epic.get("title"),
                "shipped": [{"reqKey": r["reqKey"], "title": r["title"]} for r in shipped],
                "inProgress": [
                    {
                        "reqKey": r["reqKey"],
                        "title": r["title"],
                        **_requirement_target_and_health(r, snapshot),
                    }
                    for r in in_progress
                ],
                "yetToShip": [
                    {"reqKey": r["reqKey"], "title": r["title"], "status": r["status"]} for r in yet
                ],
            }
        )

    deadline_changes = []
    for t in snapshot.tasks:
        for change in t.get("dueDateHistory") or []:
            changed_at = change.get("changedAt", "")
            try:
                when = datetime.fromisoformat(changed_at)
            except ValueError:
                continue
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            if when >= window:
                deadline_changes.append(
                    {
                        "taskKey": t["taskKey"],
                        "title": t.get("title"),
                        "from": change.get("from"),
                        "to": change.get("to"),
                        "reason": change.get("reason"),
                        "changedAt": changed_at,
                    }
                )
    deadline_changes.sort(key=lambda c: str(c["changedAt"]), reverse=True)
    return {"epics": epics_out, "recentDeadlineChanges": deadline_changes}


# ------------------------------------------------------------------- health


def health_list(snapshot: ProjectSnapshot) -> list[dict[str, Any]]:
    """§6.3: every flag in one list, sorted by severity."""
    rows = []
    for t in snapshot.tasks:
        for flag in t.get("flags", []):
            rows.append(
                {
                    "flag": flag,
                    "taskKey": t["taskKey"],
                    "title": t.get("title"),
                    "status": t["status"],
                    "assigneeId": t.get("assigneeId"),
                    "dueDate": t.get("dueDate"),
                    "slippageDays": t.get("slippageDays", 0),
                    "epicId": t.get("epicId"),
                }
            )
    rows.sort(key=lambda r: FLAG_SEVERITY.index(r["flag"]) if r["flag"] in FLAG_SEVERITY else 99)
    return rows


# -------------------------------------------------------------- governance


def _business_days_between(start: datetime, end: datetime) -> int:
    days, cur = 0, start
    while cur.date() < end.date():
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            days += 1
    return days


def governance_queue(
    snapshot: ProjectSnapshot,
    requirements_repo: RequirementsRepository,
    reports_repo: ReportsRepository,
    recent_activities: list[dict[str, Any]],
) -> dict[str, Any]:
    """§6.3 governance queue."""
    project_id = snapshot.project.get("projectId", "")
    pending_validations = [
        {"reqKey": r["reqKey"], "title": r["title"], "since": r.get("updatedAt")}
        for r in snapshot.requirements
        if r["status"] == RequirementStatus.PENDING_VALIDATION.value
    ]

    unconfirmed_verbal = []
    open_change_requests = []
    for req in snapshot.requirements:
        if req.get("validationMethod") == "VERBAL":
            for v in requirements_repo.list_children(project_id, req["reqKey"], "VAL"):
                if v.get("method") == "VERBAL" and not v.get("confirmedAt"):
                    recorded = v.get("when") or v.get("SK", "").split("#")[-1]
                    try:
                        when = datetime.fromisoformat(str(recorded))
                        if when.tzinfo is None:
                            when = when.replace(tzinfo=UTC)
                        age = _business_days_between(when, snapshot.now)
                    except ValueError:
                        age = 0
                    unconfirmed_verbal.append(
                        {
                            "reqKey": req["reqKey"],
                            "title": req["title"],
                            "validator": v.get("validator"),
                            "recordedAt": v.get("when"),
                            "businessDaysOld": age,
                            "overdue": age >= 3,
                        }
                    )
        if req.get("changePending"):
            for cr in requirements_repo.list_children(project_id, req["reqKey"], "CR"):
                if cr.get("status") == "OPEN":
                    open_change_requests.append(
                        {
                            "reqKey": req["reqKey"],
                            "crId": cr.get("crId"),
                            "description": cr.get("description"),
                            "reason": cr.get("reason"),
                            "requestedBy": cr.get("requestedBy"),
                        }
                    )

    window = snapshot.now - timedelta(days=14)
    recent_overrides = []
    recent_deadline_changes = []
    for act in recent_activities:
        try:
            when = datetime.fromisoformat(str(act.get("createdAt")))
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
        except ValueError:
            continue
        if when < window:
            continue
        if act.get("type") == "override.applied":
            recent_overrides.append(act)
        elif act.get("type") == "task.due_date_changed":
            recent_deadline_changes.append(act)

    unapproved_in_progress = [
        {"taskKey": t["taskKey"], "title": t.get("title")}
        for t in snapshot.tasks
        if t["status"] == TaskStatus.IN_PROGRESS.value
        and t.get("type") in ("FEATURE", "SUBTASK")
        and not task_traces_to_approved(t, snapshot)
    ]

    published = reports_repo.list_by_status(project_id, ReportStatus.PUBLISHED.value)
    business_members = {
        m["userId"] for m in snapshot.members if m.get("projectRole") == Role.BUSINESS.value
    }
    unacknowledged_reports = []
    for report in published:
        acks = {a["userId"] for a in reports_repo.list_acks(project_id, report["reportId"])}
        missing = business_members - acks
        if missing:
            unacknowledged_reports.append(
                {
                    "reportId": report["reportId"],
                    "periodStart": report.get("periodStart"),
                    "publishedAt": report.get("publishedAt"),
                    "awaiting": sorted(missing),
                }
            )

    return {
        "pendingValidations": pending_validations,
        "unconfirmedVerbalApprovals": unconfirmed_verbal,
        "openChangeRequests": open_change_requests,
        "recentDeadlineChanges": [
            {"summary": a.get("summary"), "reason": a.get("reason"), "at": a.get("createdAt")}
            for a in recent_deadline_changes
        ],
        "recentOverrides": [
            {"summary": a.get("summary"), "reason": a.get("reason"), "at": a.get("createdAt")}
            for a in recent_overrides
        ],
        "tasksOnUnapprovedScope": unapproved_in_progress,
        "unacknowledgedReports": unacknowledged_reports,
    }


# ------------------------------------------------------------ traceability


def traceability(
    snapshot: ProjectSnapshot, requirements_repo: RequirementsRepository
) -> list[dict[str, Any]]:
    project_id = snapshot.project.get("projectId", "")
    out = []
    for req in snapshot.requirements:
        versions = requirements_repo.list_children(project_id, req["reqKey"], "V")
        features = [t for t in snapshot.tasks if req["reqKey"] in (t.get("requirementKeys") or [])]
        feature_keys = {t["taskKey"] for t in features}
        subtasks = [t for t in snapshot.tasks if t.get("parentKey") in feature_keys]
        tasks_out = []
        for t in [*features, *subtasks]:
            tasks_out.append(
                {
                    "taskKey": t["taskKey"],
                    "type": t.get("type"),
                    "title": t.get("title"),
                    "status": t["status"],
                    "prs": [
                        {
                            "url": p.get("url"),
                            "title": p.get("title"),
                            "merged": bool(p.get("mergedAt")),
                        }
                        for p in (t.get("links") or {}).get("prs") or []
                    ],
                }
            )
        out.append(
            {
                "reqKey": req["reqKey"],
                "title": req.get("title"),
                "status": req["status"],
                "approvedVersion": int(req.get("approvedVersion", 0)),
                "versions": [
                    {
                        "versionNumber": int(v.get("versionNumber", 0)),
                        "approvedAt": v.get("approvedAt"),
                    }
                    for v in sorted(versions, key=lambda v: str(v["SK"]))
                ],
                "tasks": tasks_out,
            }
        )
    return out


# -------------------------------------------------------- pending actions


def pending_actions_for(
    snapshot: ProjectSnapshot,
    requirements_repo: RequirementsRepository,
    reports_repo: ReportsRepository,
    *,
    user_id: str,
    groups: frozenset[Role],
) -> list[dict[str, Any]]:
    project_id = snapshot.project.get("projectId", "")
    actions: list[dict[str, Any]] = []
    if Role.BUSINESS in groups:
        for req in snapshot.requirements:
            if req["status"] == RequirementStatus.PENDING_VALIDATION.value and req.get(
                "businessOwnerId"
            ) in (user_id, None):
                actions.append(
                    {
                        "type": "VALIDATE_REQUIREMENT",
                        "reqKey": req["reqKey"],
                        "title": req["title"],
                    }
                )
            if req.get("validationMethod") == "VERBAL":
                for v in requirements_repo.list_children(project_id, req["reqKey"], "VAL"):
                    if (
                        v.get("method") == "VERBAL"
                        and not v.get("confirmedAt")
                        and v.get("validatorUserId") in (user_id, None)
                    ):
                        actions.append(
                            {
                                "type": "CONFIRM_VERBAL_APPROVAL",
                                "reqKey": req["reqKey"],
                                "title": req["title"],
                            }
                        )
        for report in reports_repo.list_by_status(project_id, ReportStatus.PUBLISHED.value):
            acks = {a["userId"] for a in reports_repo.list_acks(project_id, report["reportId"])}
            if user_id not in acks:
                actions.append(
                    {
                        "type": "ACKNOWLEDGE_REPORT",
                        "reportId": report["reportId"],
                        "periodStart": report.get("periodStart"),
                    }
                )
    if Role.PM in groups:
        inbox = [
            r
            for r in snapshot.requirements
            if r["status"] in (RequirementStatus.SUBMITTED.value, RequirementStatus.IN_REVIEW.value)
        ]
        for req in sorted(inbox, key=lambda r: str(r.get("updatedAt"))):
            actions.append(
                {"type": "REVIEW_REQUIREMENT", "reqKey": req["reqKey"], "title": req["title"]}
            )
    return actions


# ------------------------------------------------------------ report draft


def build_report_content(snapshot: ProjectSnapshot) -> dict[str, Any]:
    """Deterministic §5.4 draft: structured sections, no prose generation."""
    status = business_status(snapshot)
    shipped = [s for e in status["epics"] for s in e["shipped"]]
    in_progress = [s for e in status["epics"] for s in e["inProgress"]]
    yet = [s for e in status["epics"] for s in e["yetToShip"]]
    blocked = [
        {
            "taskKey": t["taskKey"],
            "title": t.get("title"),
            "blockers": [
                {"summary": b.get("description"), "neededFrom": b.get("neededFrom")}
                for b in t.get("openBlockers", [])
            ],
        }
        for t in snapshot.tasks
        if t["status"] == TaskStatus.BLOCKED.value
    ]
    at_risk = [
        {"taskKey": r["taskKey"], "flag": r["flag"], "dueDate": r.get("dueDate")}
        for r in health_list(snapshot)
        if r["flag"] in ("AT_RISK", "OVERDUE")
    ]
    requirement_changes = [
        {"reqKey": r["reqKey"], "title": r["title"]}
        for r in snapshot.requirements
        if r.get("changePending")
    ]
    asks = [
        {
            "taskKey": b["taskKey"],
            "ask": blocker["summary"],
            "neededFrom": blocker["neededFrom"],
        }
        for b in blocked
        for blocker in b["blockers"]
        if blocker.get("neededFrom") in ("BUSINESS", "EXTERNAL")
    ]
    return {
        "shipped": shipped,
        "inProgress": in_progress,
        "yetToShip": yet,
        "blocked": blocked,
        "atRisk": at_risk,
        "deadlineChanges": status["recentDeadlineChanges"],
        "requirementChanges": requirement_changes,
        "decisions": [],
        "asks": asks,
    }
