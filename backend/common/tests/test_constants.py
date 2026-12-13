"""Sanity checks that the shared vocabulary matches the brief."""

from moche_common.constants import (
    ActivityType,
    ActorType,
    HealthFlag,
    RequirementStatus,
    Role,
    SourceType,
    TaskStatus,
    TaskType,
)


def test_roles_match_cognito_groups() -> None:
    assert {r.value for r in Role} == {"PM", "DEVELOPER", "BUSINESS"}


def test_actor_types() -> None:
    assert {a.value for a in ActorType} == {"USER", "SYSTEM", "GITHUB", "MESH"}


def test_requirement_lifecycle_states() -> None:
    assert {s.value for s in RequirementStatus} == {
        "DRAFT",
        "SUBMITTED",
        "IN_REVIEW",
        "PENDING_VALIDATION",
        "APPROVED",
        "IN_DEVELOPMENT",
        "SHIPPED",
        "REJECTED",
        "WITHDRAWN",
    }


def test_task_statuses_and_types() -> None:
    assert {s.value for s in TaskStatus} == {
        "BACKLOG",
        "TODO",
        "IN_PROGRESS",
        "IN_REVIEW",
        "BLOCKED",
        "DONE",
        "CANCELLED",
    }
    assert {t.value for t in TaskType} == {"FEATURE", "SUBTASK", "BUG", "CHORE"}


def test_health_flags() -> None:
    assert {f.value for f in HealthFlag} == {
        "OVERDUE",
        "AT_RISK",
        "STALE",
        "BLOCKED_TOO_LONG",
        "SLIPPED",
        "PR_WAITING",
    }


def test_source_types() -> None:
    assert {s.value for s in SourceType} == {
        "MEETING_NOTES",
        "EMAIL",
        "CHAT_EXCERPT",
        "BOARD_SNAPSHOT",
        "DOCUMENT_NOTE",
        "VERBAL_VALIDATION",
    }


def test_activity_types_are_dotted_lowercase() -> None:
    for activity in ActivityType:
        assert activity.value == activity.value.lower()
        assert "." in activity.value
