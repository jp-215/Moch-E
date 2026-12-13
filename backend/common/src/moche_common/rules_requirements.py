"""Requirement lifecycle state machine (§5.2) as pure code.

`check_requirement_transition` validates one transition and returns what to
record; it raises `RuleViolation` (409 with the allowed transitions) when the
move is not permitted. Handlers enforce role membership separately via the
permission matrix; this module owns sequencing and guard conditions.
"""

from dataclasses import dataclass, field

from moche_common.constants import ActivityType, RequirementStatus, Role
from moche_common.problems import ProblemError

S = RequirementStatus


class RuleViolation(ProblemError):
    def __init__(self, detail: str, allowed: list[str] | None = None) -> None:
        super().__init__(409, detail, allowedTransitions=allowed or [])


# action name -> (from statuses, to status, activity)
TRANSITIONS: dict[str, tuple[frozenset[RequirementStatus], RequirementStatus, ActivityType]] = {
    "submit": (
        frozenset({S.DRAFT}),
        S.SUBMITTED,
        ActivityType.REQUIREMENT_SUBMITTED,
    ),
    "start_review": (
        frozenset({S.SUBMITTED}),
        S.IN_REVIEW,
        ActivityType.REQUIREMENT_REVIEW_STARTED,
    ),
    "send_for_validation": (
        frozenset({S.IN_REVIEW}),
        S.PENDING_VALIDATION,
        ActivityType.REQUIREMENT_SENT_FOR_VALIDATION,
    ),
    "approve": (
        frozenset({S.PENDING_VALIDATION}),
        S.APPROVED,
        ActivityType.REQUIREMENT_VALIDATED,
    ),
    "request_changes": (
        frozenset({S.PENDING_VALIDATION}),
        S.IN_REVIEW,
        ActivityType.REQUIREMENT_CHANGES_REQUESTED,
    ),
    "reject": (
        frozenset({S.SUBMITTED, S.IN_REVIEW}),
        S.REJECTED,
        ActivityType.REQUIREMENT_REJECTED,
    ),
    "withdraw": (
        frozenset({S.DRAFT, S.SUBMITTED}),
        S.WITHDRAWN,
        ActivityType.REQUIREMENT_WITHDRAWN,
    ),
    "start_development": (
        frozenset({S.APPROVED}),
        S.IN_DEVELOPMENT,
        ActivityType.REQUIREMENT_UPDATED,
    ),
    "mark_shipped": (
        frozenset({S.IN_DEVELOPMENT, S.APPROVED}),
        S.SHIPPED,
        ActivityType.REQUIREMENT_SHIPPED,
    ),
}


def allowed_actions_from(status: RequirementStatus) -> list[str]:
    return sorted(a for a, (from_, _, _) in TRANSITIONS.items() if status in from_)


@dataclass(frozen=True)
class RequirementFacts:
    """Everything the guards need to know about the requirement and the call."""

    status: RequirementStatus
    actor_role: Role | None  # None for SYSTEM
    is_author: bool = False
    has_title: bool = True
    has_description: bool = True
    source_count: int = 0
    acceptance_criteria_count: int = 0
    has_priority: bool = False
    has_epic: bool = False
    priority_changed_from_proposed: bool = False
    reason: str | None = None
    note: str | None = None
    validation_method: str = "IN_APP"  # IN_APP or VERBAL


@dataclass(frozen=True)
class TransitionPlan:
    new_status: RequirementStatus
    activity: ActivityType
    creates_version_snapshot: bool = False
    extra_activities: list[ActivityType] = field(default_factory=list)


def check_requirement_transition(action: str, facts: RequirementFacts) -> TransitionPlan:
    if action not in TRANSITIONS:
        raise RuleViolation(f"Unknown action {action!r}.", allowed_actions_from(facts.status))
    from_, to, activity = TRANSITIONS[action]
    if facts.status not in from_:
        raise RuleViolation(
            f"Cannot {action} a requirement in status {facts.status.value}.",
            allowed_actions_from(facts.status),
        )

    role = facts.actor_role
    extra: list[ActivityType] = []

    if action == "submit":
        # Business, or the PM on the business's behalf.
        if role not in (Role.BUSINESS, Role.PM):
            raise RuleViolation("Only the business or the PM may submit.")
        if not (facts.has_title and facts.has_description):
            raise RuleViolation("A title and a description are required to submit.")
        if facts.source_count < 1:
            raise RuleViolation("At least one source must be cited to submit (§5.5).")

    elif action == "start_review":
        if role is not Role.PM:
            raise RuleViolation("Only the PM starts a review.")

    elif action == "send_for_validation":
        if role is not Role.PM:
            raise RuleViolation("Only the PM sends for validation.")
        if facts.acceptance_criteria_count < 1:
            raise RuleViolation("At least one acceptance criterion is required.")
        if not facts.has_priority:
            raise RuleViolation("A priority (MUST, SHOULD, COULD or WON'T) is required.")
        if not facts.has_epic:
            raise RuleViolation("An epic is required.")
        if facts.priority_changed_from_proposed and not (facts.reason or "").strip():
            raise RuleViolation("Changing the business's proposed priority requires a reason.")
        if facts.priority_changed_from_proposed:
            extra.append(ActivityType.REQUIREMENT_PRIORITY_CHANGED)

    elif action == "approve":
        if facts.validation_method == "VERBAL":
            if role is not Role.PM:
                raise RuleViolation("Only the PM records a verbal validation.")
        elif role is not Role.BUSINESS:
            raise RuleViolation(
                "Only the business approves in-app (the PM may record a verbal validation)."
            )
        return TransitionPlan(
            to,
            ActivityType.REQUIREMENT_VERBAL_VALIDATION_RECORDED
            if facts.validation_method == "VERBAL"
            else ActivityType.REQUIREMENT_VALIDATED,
            creates_version_snapshot=True,
            extra_activities=[ActivityType.REQUIREMENT_VERSION_CREATED],
        )

    elif action == "request_changes":
        if role is not Role.BUSINESS:
            raise RuleViolation("Only the business requests changes during validation.")
        if not (facts.note or "").strip():
            raise RuleViolation("A note is required when requesting changes.")

    elif action == "reject":
        if role is not Role.PM:
            raise RuleViolation("Only the PM rejects.")
        if not (facts.reason or "").strip():
            raise RuleViolation("A reason is required to reject.")

    elif action == "withdraw":
        if role is not Role.BUSINESS or not facts.is_author:
            raise RuleViolation("Only the business author withdraws.")

    elif action == "start_development":
        if role is not None:
            raise RuleViolation("IN_DEVELOPMENT is set by the system when work starts.")

    elif action == "mark_shipped" and role is not Role.PM:
        raise RuleViolation("Only the PM marks a requirement shipped.")

    return TransitionPlan(to, activity, extra_activities=extra)


def approved_statuses() -> frozenset[RequirementStatus]:
    """Statuses that count as 'has an approved version' for task tracing (§5.3)."""
    return frozenset({S.APPROVED, S.IN_DEVELOPMENT, S.SHIPPED})
