"""The permission matrix from §4 as pure code.

`is_allowed(role, action, ctx)` answers "may this role do this action in this
situation". Ownership and lifecycle conditions come in through
`PermissionContext`. Reason requirements and state-machine rules (§5.2, §5.3)
are enforced separately by the rules modules; `REASON_REQUIRED` records which
actions always need one.
"""

from dataclasses import dataclass
from enum import StrEnum

from moche_common.constants import RequirementStatus, Role


class Action(StrEnum):
    # Projects (§4 rows 1-2)
    CREATE_PROJECT = "create_project"
    MANAGE_MEMBERS = "manage_members"
    MANAGE_EPICS = "manage_epics"
    # Requirements (rows 3-9)
    DRAFT_REQUIREMENT = "draft_requirement"
    EDIT_REQUIREMENT = "edit_requirement"
    PROPOSE_PRIORITY = "propose_priority"
    CHANGE_PRIORITY_AFTER_SUBMISSION = "change_priority_after_submission"
    APPROVE_REQUIREMENT = "approve_requirement"
    RECORD_VERBAL_VALIDATION = "record_verbal_validation"
    REQUEST_REQUIREMENT_CHANGE = "request_requirement_change"
    MARK_REQUIREMENT_SHIPPED = "mark_requirement_shipped"
    # Tasks (rows 10-18)
    CREATE_TASK = "create_task"  # features, bugs, chores
    CREATE_SUBTASK = "create_subtask"
    MANAGE_TASK_ASSIGNMENT = "manage_task_assignment"  # assign, priority, estimate
    SET_DUE_DATE = "set_due_date"
    MOVE_TASK_STATUS = "move_task_status"
    POST_UPDATE = "post_update"
    RAISE_BLOCKER = "raise_blocker"
    RESOLVE_BLOCKER = "resolve_blocker"
    LINK_PR = "link_pr"
    # Sources and views (rows 19-22)
    CAPTURE_SOURCE = "capture_source"
    VIEW_BOARD = "view_board"
    VIEW_HEALTH_GOVERNANCE = "view_health_governance"
    VIEW_BUSINESS_STATUS = "view_business_status"
    # Reports and audit (rows 23-25)
    MANAGE_REPORTS = "manage_reports"  # draft, edit, publish
    ACKNOWLEDGE_REPORT = "acknowledge_report"
    VIEW_AUDIT_LOG = "view_audit_log"


class AuditScope(StrEnum):
    """Row 25: what slice of the audit log each role may see."""

    ALL = "ALL"
    OWN_TASKS = "OWN_TASKS"
    OWN_REQUIREMENTS = "OWN_REQUIREMENTS"


@dataclass(frozen=True)
class PermissionContext:
    """Situation flags for the conditional rows of the matrix."""

    is_own_task: bool = False
    is_own_draft: bool = False
    is_own_blocker: bool = False
    parent_feature_assigned_to_user: bool = False
    requirement_status: RequirementStatus | None = None


# Actions that always require a non-empty reason (§4, §5).
REASON_REQUIRED: frozenset[Action] = frozenset(
    {Action.CHANGE_PRIORITY_AFTER_SUBMISSION, Action.SET_DUE_DATE}
)

_PM_ONLY: frozenset[Action] = frozenset(
    {
        Action.CREATE_PROJECT,
        Action.MANAGE_MEMBERS,
        Action.MANAGE_EPICS,
        Action.CHANGE_PRIORITY_AFTER_SUBMISSION,
        Action.RECORD_VERBAL_VALIDATION,
        Action.MARK_REQUIREMENT_SHIPPED,
        Action.CREATE_TASK,
        Action.MANAGE_TASK_ASSIGNMENT,
        Action.SET_DUE_DATE,
        Action.VIEW_HEALTH_GOVERNANCE,
        Action.MANAGE_REPORTS,
    }
)

_PM_AND_BUSINESS: frozenset[Action] = frozenset(
    {
        Action.DRAFT_REQUIREMENT,
        Action.PROPOSE_PRIORITY,
        Action.REQUEST_REQUIREMENT_CHANGE,
    }
)

_BUSINESS_ONLY: frozenset[Action] = frozenset(
    {Action.APPROVE_REQUIREMENT, Action.ACKNOWLEDGE_REPORT}
)

_EVERY_MEMBER: frozenset[Action] = frozenset(
    {Action.CAPTURE_SOURCE, Action.VIEW_BUSINESS_STATUS, Action.VIEW_AUDIT_LOG}
)

# PM unconditionally; developer only on their own work.
_PM_OR_OWN_TASK: frozenset[Action] = frozenset(
    {Action.MOVE_TASK_STATUS, Action.POST_UPDATE, Action.RAISE_BLOCKER, Action.LINK_PR}
)


def is_allowed(role: Role, action: Action, ctx: PermissionContext | None = None) -> bool:
    ctx = ctx or PermissionContext()
    if action in _PM_ONLY:
        return role is Role.PM
    if action in _PM_AND_BUSINESS:
        return role in (Role.PM, Role.BUSINESS)
    if action in _BUSINESS_ONLY:
        return role is Role.BUSINESS
    if action in _EVERY_MEMBER:
        return True
    if action in _PM_OR_OWN_TASK:
        return role is Role.PM or (role is Role.DEVELOPER and ctx.is_own_task)
    if action is Action.EDIT_REQUIREMENT:
        # PM while it is in review; business own drafts only.
        if role is Role.PM:
            return ctx.requirement_status is RequirementStatus.IN_REVIEW
        if role is Role.BUSINESS:
            return ctx.is_own_draft
        return False
    if action is Action.CREATE_SUBTASK:
        return role is Role.PM or (role is Role.DEVELOPER and ctx.parent_feature_assigned_to_user)
    if action is Action.RESOLVE_BLOCKER:
        return role is Role.PM or (role is Role.DEVELOPER and ctx.is_own_blocker)
    if action is Action.VIEW_BOARD:
        return role in (Role.PM, Role.DEVELOPER)
    return False


def any_role_allowed(
    roles: frozenset[Role], action: Action, ctx: PermissionContext | None = None
) -> bool:
    """A user in several groups may act if any of their roles allows it."""
    return any(is_allowed(role, action, ctx) for role in roles)


def audit_scope(role: Role) -> AuditScope:
    if role is Role.PM:
        return AuditScope.ALL
    if role is Role.DEVELOPER:
        return AuditScope.OWN_TASKS
    return AuditScope.OWN_REQUIREMENTS
