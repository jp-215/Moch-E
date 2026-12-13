"""Task state machine (§5.3) as pure code.

`check_task_transition` validates a status move and says what to record.
Blockers are not moved through here: raising a blocker sets BLOCKED, and
resolving the last one restores the previous status (repository logic).
"""

from dataclasses import dataclass, field

from moche_common.constants import ActivityType, Role, TaskStatus, TaskType
from moche_common.rules_requirements import RuleViolation

T = TaskStatus

OPEN_STATUSES: frozenset[TaskStatus] = frozenset(
    {T.BACKLOG, T.TODO, T.IN_PROGRESS, T.IN_REVIEW, T.BLOCKED}
)

# Normal-path moves (overrides can do more).
GRAPH: dict[TaskStatus, frozenset[TaskStatus]] = {
    T.BACKLOG: frozenset({T.TODO, T.CANCELLED}),
    T.TODO: frozenset({T.IN_PROGRESS, T.BACKLOG, T.CANCELLED}),
    T.IN_PROGRESS: frozenset({T.IN_REVIEW, T.TODO, T.CANCELLED}),
    T.IN_REVIEW: frozenset({T.DONE, T.IN_PROGRESS, T.CANCELLED}),
    T.BLOCKED: frozenset(),  # only blocker resolution leaves BLOCKED
    T.DONE: frozenset({T.IN_PROGRESS}),  # reopen, PM only
    T.CANCELLED: frozenset(),
}


def allowed_targets(status: TaskStatus) -> list[str]:
    return sorted(s.value for s in GRAPH.get(status, frozenset()))


@dataclass(frozen=True)
class TaskFacts:
    status: TaskStatus
    target: TaskStatus
    actor_role: Role | None  # None => automation (GITHUB/SYSTEM)
    is_assignee: bool = False
    task_type: TaskType = TaskType.FEATURE
    traces_to_approved: bool = False
    linked_pr_count: int = 0
    all_linked_prs_merged: bool = False
    open_blocker_count: int = 0
    is_override: bool = False
    reason: str | None = None


@dataclass(frozen=True)
class TaskTransitionPlan:
    new_status: TaskStatus
    activities: list[ActivityType] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def check_task_transition(facts: TaskFacts) -> TaskTransitionPlan:
    role, cur, to = facts.actor_role, facts.status, facts.target
    reason_given = bool((facts.reason or "").strip())
    warnings: list[str] = []

    if cur == to:
        raise RuleViolation(f"The task is already {cur.value}.", allowed_targets(cur))
    if cur is T.BLOCKED and not facts.is_override:
        raise RuleViolation("A blocked task moves by resolving its blockers.", allowed_targets(cur))

    # PM override: any transition, reason required, logged as override.applied.
    if facts.is_override:
        if role is not Role.PM:
            raise RuleViolation("Only the PM overrides a transition.")
        if not reason_given:
            raise RuleViolation("An override requires a reason.")
        return TaskTransitionPlan(
            to, [ActivityType.TASK_STATUS_CHANGED, ActivityType.OVERRIDE_APPLIED]
        )

    if to not in GRAPH.get(cur, frozenset()):
        raise RuleViolation(f"Cannot move {cur.value} → {to.value}.", allowed_targets(cur))

    is_actor_pm = role is Role.PM
    acting_assignee = facts.is_assignee and role is Role.DEVELOPER
    automation = role is None

    if to is T.CANCELLED:
        if not is_actor_pm or not reason_given:
            raise RuleViolation("Only the PM cancels a task, with a reason.")
        return TaskTransitionPlan(to, [ActivityType.TASK_CANCELLED])

    if cur is T.DONE and to is T.IN_PROGRESS:
        if not is_actor_pm or not reason_given:
            raise RuleViolation("Only the PM reopens a task, with a reason.")
        return TaskTransitionPlan(to, [ActivityType.TASK_REOPENED])

    if cur is T.BACKLOG and to is T.TODO:
        if not is_actor_pm:
            raise RuleViolation("Only the PM moves BACKLOG → TODO.")

    elif cur is T.TODO and to is T.IN_PROGRESS:
        if not (acting_assignee or is_actor_pm):
            raise RuleViolation("Only the assignee starts a task.")
        if facts.task_type in (TaskType.FEATURE, TaskType.SUBTASK) and not (
            facts.traces_to_approved
        ):
            raise RuleViolation(
                "This task does not trace to a requirement with an approved "
                "version. Ask the PM to override with a reason, or wait for "
                "approval. Bugs and chores are exempt."
            )

    elif cur is T.IN_PROGRESS and to is T.IN_REVIEW:
        if not (acting_assignee or is_actor_pm or automation):
            raise RuleViolation("Only the assignee sends a task to review.")
        if facts.linked_pr_count == 0:
            warnings.append("No PR is linked to this task.")

    elif cur is T.IN_REVIEW and to is T.DONE:
        if automation:
            pass  # GitHub moves it when every linked PR is merged.
        elif acting_assignee or is_actor_pm:
            if not (facts.linked_pr_count > 0 and facts.all_linked_prs_merged):
                raise RuleViolation(
                    "Every linked PR must be merged before DONE (or a PM override with a reason)."
                )
        else:
            raise RuleViolation("Only the assignee or the PM completes a task.")

    elif not (acting_assignee or is_actor_pm):
        raise RuleViolation("Only the assignee or the PM moves this task.")

    return TaskTransitionPlan(to, [ActivityType.TASK_STATUS_CHANGED], warnings)
