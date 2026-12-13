"""Every §5.2 requirement transition: allowed and refused cases."""

import pytest
from moche_common.constants import RequirementStatus as S
from moche_common.constants import Role
from moche_common.rules_requirements import (
    RequirementFacts,
    RuleViolation,
    allowed_actions_from,
    check_requirement_transition,
)

PM, DEV, BIZ = Role.PM, Role.DEVELOPER, Role.BUSINESS


def facts(**overrides: object) -> RequirementFacts:
    base: dict[str, object] = {
        "status": S.DRAFT,
        "actor_role": BIZ,
        "is_author": True,
        "source_count": 1,
        "acceptance_criteria_count": 1,
        "has_priority": True,
        "has_epic": True,
    }
    base.update(overrides)
    return RequirementFacts(**base)  # type: ignore[arg-type]


# --- submit (DRAFT → SUBMITTED): business or PM on their behalf -------------


def test_submit_allowed_for_business_and_pm() -> None:
    for role in (BIZ, PM):
        plan = check_requirement_transition("submit", facts(actor_role=role))
        assert plan.new_status is S.SUBMITTED


def test_submit_refused_for_developer_missing_source_or_fields() -> None:
    with pytest.raises(RuleViolation):
        check_requirement_transition("submit", facts(actor_role=DEV))
    with pytest.raises(RuleViolation):
        check_requirement_transition("submit", facts(source_count=0))
    with pytest.raises(RuleViolation):
        check_requirement_transition("submit", facts(has_title=False))
    with pytest.raises(RuleViolation):
        check_requirement_transition("submit", facts(status=S.SUBMITTED))


# --- start_review (SUBMITTED → IN_REVIEW): PM -------------------------------


def test_start_review() -> None:
    plan = check_requirement_transition("start_review", facts(status=S.SUBMITTED, actor_role=PM))
    assert plan.new_status is S.IN_REVIEW
    with pytest.raises(RuleViolation):
        check_requirement_transition("start_review", facts(status=S.SUBMITTED, actor_role=BIZ))
    with pytest.raises(RuleViolation):
        check_requirement_transition("start_review", facts(status=S.DRAFT, actor_role=PM))


# --- send_for_validation (IN_REVIEW → PENDING_VALIDATION): PM + guards ------


def test_send_for_validation_guards() -> None:
    good = facts(status=S.IN_REVIEW, actor_role=PM)
    assert (
        check_requirement_transition("send_for_validation", good).new_status is S.PENDING_VALIDATION
    )
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "send_for_validation",
            facts(status=S.IN_REVIEW, actor_role=PM, acceptance_criteria_count=0),
        )
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "send_for_validation", facts(status=S.IN_REVIEW, actor_role=PM, has_priority=False)
        )
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "send_for_validation", facts(status=S.IN_REVIEW, actor_role=PM, has_epic=False)
        )
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "send_for_validation", facts(status=S.IN_REVIEW, actor_role=DEV)
        )


def test_priority_change_from_proposed_needs_reason() -> None:
    changed = facts(status=S.IN_REVIEW, actor_role=PM, priority_changed_from_proposed=True)
    with pytest.raises(RuleViolation):
        check_requirement_transition("send_for_validation", changed)
    with_reason = facts(
        status=S.IN_REVIEW,
        actor_role=PM,
        priority_changed_from_proposed=True,
        reason="MoSCoW rebalance after capacity review",
    )
    plan = check_requirement_transition("send_for_validation", with_reason)
    assert len(plan.extra_activities) == 1


# --- approve (PENDING_VALIDATION → APPROVED) --------------------------------


def test_approve_in_app_business_only_creates_snapshot() -> None:
    plan = check_requirement_transition(
        "approve", facts(status=S.PENDING_VALIDATION, actor_role=BIZ)
    )
    assert plan.new_status is S.APPROVED
    assert plan.creates_version_snapshot
    with pytest.raises(RuleViolation):
        check_requirement_transition("approve", facts(status=S.PENDING_VALIDATION, actor_role=PM))
    with pytest.raises(RuleViolation):
        check_requirement_transition("approve", facts(status=S.PENDING_VALIDATION, actor_role=DEV))


def test_verbal_validation_recorded_by_pm_only() -> None:
    plan = check_requirement_transition(
        "approve",
        facts(status=S.PENDING_VALIDATION, actor_role=PM, validation_method="VERBAL"),
    )
    assert plan.new_status is S.APPROVED
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "approve",
            facts(status=S.PENDING_VALIDATION, actor_role=BIZ, validation_method="VERBAL"),
        )


# --- request_changes (PENDING_VALIDATION → IN_REVIEW): business + note ------


def test_request_changes() -> None:
    plan = check_requirement_transition(
        "request_changes",
        facts(status=S.PENDING_VALIDATION, actor_role=BIZ, note="Add VAT number"),
    )
    assert plan.new_status is S.IN_REVIEW
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "request_changes", facts(status=S.PENDING_VALIDATION, actor_role=BIZ)
        )
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "request_changes",
            facts(status=S.PENDING_VALIDATION, actor_role=PM, note="x"),
        )


# --- reject (SUBMITTED/IN_REVIEW → REJECTED): PM + reason -------------------


def test_reject() -> None:
    for status in (S.SUBMITTED, S.IN_REVIEW):
        plan = check_requirement_transition(
            "reject", facts(status=status, actor_role=PM, reason="duplicate")
        )
        assert plan.new_status is S.REJECTED
    with pytest.raises(RuleViolation):
        check_requirement_transition("reject", facts(status=S.IN_REVIEW, actor_role=PM))
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "reject", facts(status=S.PENDING_VALIDATION, actor_role=PM, reason="x")
        )


# --- withdraw (DRAFT/SUBMITTED → WITHDRAWN): business author ----------------


def test_withdraw_business_author_only() -> None:
    for status in (S.DRAFT, S.SUBMITTED):
        plan = check_requirement_transition(
            "withdraw", facts(status=status, actor_role=BIZ, is_author=True)
        )
        assert plan.new_status is S.WITHDRAWN
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "withdraw", facts(status=S.DRAFT, actor_role=BIZ, is_author=False)
        )
    with pytest.raises(RuleViolation):
        check_requirement_transition(
            "withdraw", facts(status=S.DRAFT, actor_role=PM, is_author=True)
        )


# --- system + PM tail transitions -------------------------------------------


def test_start_development_system_only() -> None:
    plan = check_requirement_transition(
        "start_development", facts(status=S.APPROVED, actor_role=None)
    )
    assert plan.new_status is S.IN_DEVELOPMENT
    with pytest.raises(RuleViolation):
        check_requirement_transition("start_development", facts(status=S.APPROVED, actor_role=PM))


def test_mark_shipped_pm_only() -> None:
    plan = check_requirement_transition(
        "mark_shipped", facts(status=S.IN_DEVELOPMENT, actor_role=PM)
    )
    assert plan.new_status is S.SHIPPED
    with pytest.raises(RuleViolation):
        check_requirement_transition("mark_shipped", facts(status=S.IN_DEVELOPMENT, actor_role=BIZ))
    with pytest.raises(RuleViolation):
        check_requirement_transition("mark_shipped", facts(status=S.SUBMITTED, actor_role=PM))


def test_terminal_states_allow_nothing() -> None:
    for status in (S.REJECTED, S.WITHDRAWN, S.SHIPPED):
        assert allowed_actions_from(status) == []


def test_409_lists_allowed_transitions() -> None:
    with pytest.raises(RuleViolation) as excinfo:
        check_requirement_transition("approve", facts(status=S.DRAFT, actor_role=BIZ))
    assert "submit" in excinfo.value.extensions["allowedTransitions"]
