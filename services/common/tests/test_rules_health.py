"""Health flags and epic RAG (§6.1) against the documented thresholds."""

from datetime import UTC, datetime, timedelta

from moche_common.constants import EpicHealth, HealthFlag
from moche_common.rules_health import epic_health, slippage_days, task_flags

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def iso(days: float) -> str:
    return (NOW + timedelta(days=days)).isoformat()


def test_overdue_and_at_risk() -> None:
    overdue = {"status": "IN_PROGRESS", "dueDate": iso(-1)}
    assert HealthFlag.OVERDUE in task_flags(overdue, now=NOW)
    at_risk = {"status": "IN_PROGRESS", "dueDate": iso(2)}
    assert HealthFlag.AT_RISK in task_flags(at_risk, now=NOW)
    in_review = {"status": "IN_REVIEW", "dueDate": iso(2)}
    assert HealthFlag.AT_RISK not in task_flags(in_review, now=NOW)
    done = {"status": "DONE", "dueDate": iso(-5)}
    assert task_flags(done, now=NOW) == []


def test_stale_and_blocked_too_long() -> None:
    stale = {"status": "IN_PROGRESS", "lastActivityAt": iso(-4)}
    assert HealthFlag.STALE in task_flags(stale, now=NOW)
    fresh = {"status": "IN_PROGRESS", "lastActivityAt": iso(-1)}
    assert HealthFlag.STALE not in task_flags(fresh, now=NOW)
    blocked = {
        "status": "BLOCKED",
        "openBlockers": [{"raisedAt": iso(-3)}],
    }
    assert HealthFlag.BLOCKED_TOO_LONG in task_flags(blocked, now=NOW)
    recent_block = {"status": "BLOCKED", "openBlockers": [{"raisedAt": iso(-1)}]}
    assert HealthFlag.BLOCKED_TOO_LONG not in task_flags(recent_block, now=NOW)


def test_slipped_and_pr_waiting() -> None:
    history = [{"from": iso(0), "to": iso(7), "changedAt": iso(-1)}]
    assert slippage_days(history) == 7
    slipped = {"status": "TODO", "dueDateHistory": history}
    assert HealthFlag.SLIPPED in task_flags(slipped, now=NOW)
    pr_waiting = {
        "status": "IN_REVIEW",
        "openPrs": [{"openedAt": iso(-3), "reviewedAt": None}],
    }
    assert HealthFlag.PR_WAITING in task_flags(pr_waiting, now=NOW)
    reviewed = {
        "status": "IN_REVIEW",
        "openPrs": [{"openedAt": iso(-3), "reviewedAt": iso(-2)}],
    }
    assert HealthFlag.PR_WAITING not in task_flags(reviewed, now=NOW)


def test_epic_rag() -> None:
    red = [{"flags": [HealthFlag.OVERDUE.value], "status": "IN_PROGRESS"}]
    assert epic_health(red, now=NOW) is EpicHealth.RED
    amber = [{"flags": [HealthFlag.AT_RISK.value], "status": "TODO"}]
    assert epic_health(amber, now=NOW) is EpicHealth.AMBER
    blocked = [{"flags": [], "status": "BLOCKED"}]
    assert epic_health(blocked, now=NOW) is EpicHealth.AMBER
    recent_slip = [
        {
            "flags": [HealthFlag.SLIPPED.value],
            "status": "TODO",
            "dueDateHistory": [{"from": iso(0), "to": iso(7), "changedAt": iso(-2)}],
        }
    ]
    assert epic_health(recent_slip, now=NOW) is EpicHealth.AMBER
    old_slip = [
        {
            "flags": [HealthFlag.SLIPPED.value],
            "status": "TODO",
            "dueDateHistory": [{"from": iso(-40), "to": iso(-30), "changedAt": iso(-30)}],
        }
    ]
    assert epic_health(old_slip, now=NOW) is EpicHealth.GREEN
    assert epic_health([{"flags": [], "status": "TODO"}], now=NOW) is EpicHealth.GREEN
