"""Delay/risk flags and epic RAG (§6.1) as pure code over task dicts."""

from datetime import UTC, datetime, timedelta
from typing import Any

from moche_common.constants import (
    DEFAULT_HEALTH_THRESHOLDS,
    EpicHealth,
    HealthFlag,
    TaskStatus,
)

DONE_LIKE = {TaskStatus.DONE.value, TaskStatus.CANCELLED.value}


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        parsed = datetime.fromisoformat(ts)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def slippage_days(due_date_history: list[dict[str, Any]]) -> int:
    """Total days the due date has moved later across its history."""
    total = 0
    for change in due_date_history:
        old, new = _parse(change.get("from")), _parse(change.get("to"))
        if old and new and new > old:
            total += (new - old).days
    return total


def task_flags(
    task: dict[str, Any],
    *,
    now: datetime,
    thresholds: dict[str, int] | None = None,
) -> list[HealthFlag]:
    t = {**DEFAULT_HEALTH_THRESHOLDS, **(thresholds or {})}
    status = str(task.get("status", ""))
    flags: list[HealthFlag] = []
    if status in DONE_LIKE:
        return flags

    due = _parse(task.get("dueDate"))
    if due and due < now:
        flags.append(HealthFlag.OVERDUE)
    elif (
        due
        and due <= now + timedelta(days=int(t["atRiskDays"]))
        and status
        not in (
            TaskStatus.IN_REVIEW.value,
            TaskStatus.DONE.value,
        )
    ):
        flags.append(HealthFlag.AT_RISK)

    last_activity = _parse(task.get("lastActivityAt"))
    if (
        status == TaskStatus.IN_PROGRESS.value
        and last_activity
        and last_activity < now - timedelta(days=int(t["staleDays"]))
    ):
        flags.append(HealthFlag.STALE)

    for blocker in task.get("openBlockers", []):
        raised = _parse(blocker.get("raisedAt"))
        if raised and raised < now - timedelta(days=int(t["blockedTooLongDays"])):
            flags.append(HealthFlag.BLOCKED_TOO_LONG)
            break

    if slippage_days(task.get("dueDateHistory", [])) > 0:
        flags.append(HealthFlag.SLIPPED)

    for pr in task.get("openPrs", []):
        opened = _parse(pr.get("openedAt"))
        if (
            opened
            and not pr.get("reviewedAt")
            and opened < now - timedelta(days=int(t["prWaitingDays"]))
        ):
            flags.append(HealthFlag.PR_WAITING)
            break

    return flags


def epic_health(
    tasks_with_flags: list[dict[str, Any]],
    *,
    now: datetime,
    thresholds: dict[str, int] | None = None,
) -> EpicHealth:
    """RED if OVERDUE/BLOCKED_TOO_LONG; AMBER on risk signals; else GREEN."""
    t = {**DEFAULT_HEALTH_THRESHOLDS, **(thresholds or {})}
    amber = False
    window = now - timedelta(days=int(t["recentWindowDays"]))
    for task in tasks_with_flags:
        flags = set(task.get("flags", []))
        if HealthFlag.OVERDUE.value in flags or HealthFlag.BLOCKED_TOO_LONG.value in flags:
            return EpicHealth.RED
        if (
            flags
            & {
                HealthFlag.AT_RISK.value,
                HealthFlag.STALE.value,
                HealthFlag.PR_WAITING.value,
            }
            or task.get("status") == TaskStatus.BLOCKED.value
        ):
            amber = True
        if HealthFlag.SLIPPED.value in flags:
            for change in task.get("dueDateHistory", []):
                changed_at = _parse(change.get("changedAt"))
                if changed_at and changed_at >= window:
                    amber = True
                    break
    return EpicHealth.AMBER if amber else EpicHealth.GREEN
