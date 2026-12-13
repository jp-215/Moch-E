"""Every §5.3 task rule: allowed and refused cases."""

import pytest
from moche_common.constants import ActivityType, Role, TaskType
from moche_common.constants import TaskStatus as T
from moche_common.rules_requirements import RuleViolation
from moche_common.rules_tasks import TaskFacts, check_task_transition

PM, DEV = Role.PM, Role.DEVELOPER


def facts(**overrides: object) -> TaskFacts:
    base: dict[str, object] = {
        "status": T.TODO,
        "target": T.IN_PROGRESS,
        "actor_role": DEV,
        "is_assignee": True,
        "task_type": TaskType.SUBTASK,
        "traces_to_approved": True,
    }
    base.update(overrides)
    return TaskFacts(**base)  # type: ignore[arg-type]


def test_backlog_to_todo_pm_only() -> None:
    ok = facts(status=T.BACKLOG, target=T.TODO, actor_role=PM, is_assignee=False)
    assert check_task_transition(ok).new_status is T.TODO
    with pytest.raises(RuleViolation):
        check_task_transition(facts(status=T.BACKLOG, target=T.TODO, actor_role=DEV))


def test_start_requires_assignee_and_approved_trace() -> None:
    assert check_task_transition(facts()).new_status is T.IN_PROGRESS
    # not the assignee
    with pytest.raises(RuleViolation):
        check_task_transition(facts(is_assignee=False))
    # feature/subtask without approved trace → 409 with the reason
    with pytest.raises(RuleViolation) as excinfo:
        check_task_transition(facts(traces_to_approved=False))
    assert "approved" in str(excinfo.value)
    # bugs and chores are exempt
    for exempt in (TaskType.BUG, TaskType.CHORE):
        plan = check_task_transition(facts(task_type=exempt, traces_to_approved=False))
        assert plan.new_status is T.IN_PROGRESS


def test_unapproved_scope_pm_override_with_reason() -> None:
    override = facts(
        actor_role=PM,
        is_assignee=False,
        traces_to_approved=False,
        is_override=True,
        reason="Business gave the go-ahead on the Thursday call",
    )
    plan = check_task_transition(override)
    assert ActivityType.OVERRIDE_APPLIED in plan.activities
    with pytest.raises(RuleViolation):
        check_task_transition(
            facts(actor_role=PM, traces_to_approved=False, is_override=True)
        )  # no reason
    with pytest.raises(RuleViolation):
        check_task_transition(facts(actor_role=DEV, is_override=True, reason="nope"))  # not PM


def test_to_review_warns_without_pr() -> None:
    plan = check_task_transition(facts(status=T.IN_PROGRESS, target=T.IN_REVIEW, linked_pr_count=0))
    assert plan.warnings
    plan = check_task_transition(facts(status=T.IN_PROGRESS, target=T.IN_REVIEW, linked_pr_count=1))
    assert not plan.warnings


def test_done_requires_all_prs_merged_or_automation() -> None:
    merged = facts(
        status=T.IN_REVIEW,
        target=T.DONE,
        linked_pr_count=1,
        all_linked_prs_merged=True,
    )
    assert check_task_transition(merged).new_status is T.DONE
    with pytest.raises(RuleViolation):
        check_task_transition(
            facts(status=T.IN_REVIEW, target=T.DONE, linked_pr_count=1, all_linked_prs_merged=False)
        )
    # automation (GitHub) may complete it
    auto = facts(status=T.IN_REVIEW, target=T.DONE, actor_role=None, is_assignee=False)
    assert check_task_transition(auto).new_status is T.DONE


def test_blocked_moves_only_by_resolution_or_override() -> None:
    with pytest.raises(RuleViolation):
        check_task_transition(facts(status=T.BLOCKED, target=T.IN_PROGRESS))
    plan = check_task_transition(
        facts(
            status=T.BLOCKED,
            target=T.IN_PROGRESS,
            actor_role=PM,
            is_override=True,
            reason="unblocking manually",
        )
    )
    assert ActivityType.OVERRIDE_APPLIED in plan.activities


def test_cancel_and_reopen_pm_with_reason() -> None:
    cancel = facts(status=T.TODO, target=T.CANCELLED, actor_role=PM, reason="descoped")
    assert ActivityType.TASK_CANCELLED in check_task_transition(cancel).activities
    with pytest.raises(RuleViolation):
        check_task_transition(facts(status=T.TODO, target=T.CANCELLED, actor_role=DEV, reason="x"))
    with pytest.raises(RuleViolation):
        check_task_transition(facts(status=T.TODO, target=T.CANCELLED, actor_role=PM))
    reopen = facts(status=T.DONE, target=T.IN_PROGRESS, actor_role=PM, reason="regression")
    assert ActivityType.TASK_REOPENED in check_task_transition(reopen).activities
    with pytest.raises(RuleViolation):
        check_task_transition(
            facts(status=T.DONE, target=T.IN_PROGRESS, actor_role=DEV, reason="x")
        )


def test_unknown_edge_refused_with_allowed_list() -> None:
    with pytest.raises(RuleViolation) as excinfo:
        check_task_transition(facts(status=T.BACKLOG, target=T.DONE, actor_role=PM))
    assert "TODO" in excinfo.value.extensions["allowedTransitions"]
