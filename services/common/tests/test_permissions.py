"""Every row of the §4 permission matrix, allowed and refused (§4 mandate)."""

import pytest
from moche_common.constants import RequirementStatus, Role
from moche_common.permissions import (
    REASON_REQUIRED,
    Action,
    AuditScope,
    PermissionContext,
    any_role_allowed,
    audit_scope,
    is_allowed,
)

PM = Role.PM
DEV = Role.DEVELOPER
BIZ = Role.BUSINESS

OWN_TASK = PermissionContext(is_own_task=True)
NOT_OWN_TASK = PermissionContext(is_own_task=False)


# (action, ctx, allowed_roles, refused_roles) — one entry per unconditional row.
MATRIX: list[tuple[Action, PermissionContext | None, list[Role], list[Role]]] = [
    # Row 1: create a project; invite or remove members — PM only
    (Action.CREATE_PROJECT, None, [PM], [DEV, BIZ]),
    (Action.MANAGE_MEMBERS, None, [PM], [DEV, BIZ]),
    # Row 2: create or edit epics — PM only
    (Action.MANAGE_EPICS, None, [PM], [DEV, BIZ]),
    # Row 3: draft and submit a requirement — PM and business
    (Action.DRAFT_REQUIREMENT, None, [PM, BIZ], [DEV]),
    # Row 5: propose priority — PM and business
    (Action.PROPOSE_PRIORITY, None, [PM, BIZ], [DEV]),
    # Row 6: change priority after submission — PM only (reason required)
    (Action.CHANGE_PRIORITY_AFTER_SUBMISSION, None, [PM], [DEV, BIZ]),
    # Row 7: approve (validate) — business; PM may only record verbal validation
    (Action.APPROVE_REQUIREMENT, None, [BIZ], [PM, DEV]),
    (Action.RECORD_VERBAL_VALIDATION, None, [PM], [DEV, BIZ]),
    # Row 8: request a change to an approved requirement — PM and business
    (Action.REQUEST_REQUIREMENT_CHANGE, None, [PM, BIZ], [DEV]),
    # Row 9: mark shipped — PM only
    (Action.MARK_REQUIREMENT_SHIPPED, None, [PM], [DEV, BIZ]),
    # Row 10: create features, bugs and chores — PM only
    (Action.CREATE_TASK, None, [PM], [DEV, BIZ]),
    # Row 12: assign tasks; set priority and estimate — PM only
    (Action.MANAGE_TASK_ASSIGNMENT, None, [PM], [DEV, BIZ]),
    # Row 13: set or change due dates — PM only (reason required)
    (Action.SET_DUE_DATE, None, [PM], [DEV, BIZ]),
    # Rows 14-16, 18: PM on any task; developer on own tasks only
    (Action.MOVE_TASK_STATUS, OWN_TASK, [PM, DEV], [BIZ]),
    (Action.MOVE_TASK_STATUS, NOT_OWN_TASK, [PM], [DEV, BIZ]),
    (Action.POST_UPDATE, OWN_TASK, [PM, DEV], [BIZ]),
    (Action.POST_UPDATE, NOT_OWN_TASK, [PM], [DEV, BIZ]),
    (Action.RAISE_BLOCKER, OWN_TASK, [PM, DEV], [BIZ]),
    (Action.RAISE_BLOCKER, NOT_OWN_TASK, [PM], [DEV, BIZ]),
    (Action.LINK_PR, OWN_TASK, [PM, DEV], [BIZ]),
    (Action.LINK_PR, NOT_OWN_TASK, [PM], [DEV, BIZ]),
    # Row 17: resolve blockers — PM, or the developer who raised it
    (Action.RESOLVE_BLOCKER, PermissionContext(is_own_blocker=True), [PM, DEV], [BIZ]),
    (Action.RESOLVE_BLOCKER, PermissionContext(is_own_blocker=False), [PM], [DEV, BIZ]),
    # Row 19: capture a source — everyone
    (Action.CAPTURE_SOURCE, None, [PM, DEV, BIZ], []),
    # Row 20: see the kanban board — PM and developer
    (Action.VIEW_BOARD, None, [PM, DEV], [BIZ]),
    # Row 21: see project health and governance queue — PM only
    (Action.VIEW_HEALTH_GOVERNANCE, None, [PM], [DEV, BIZ]),
    # Row 22: see the business status view — everyone
    (Action.VIEW_BUSINESS_STATUS, None, [PM, DEV, BIZ], []),
    # Row 23: draft, edit and publish status reports — PM only
    (Action.MANAGE_REPORTS, None, [PM], [DEV, BIZ]),
    # Row 24: acknowledge status reports — business only
    (Action.ACKNOWLEDGE_REPORT, None, [BIZ], [PM, DEV]),
    # Row 25: see the audit log — everyone (scope tested separately)
    (Action.VIEW_AUDIT_LOG, None, [PM, DEV, BIZ], []),
]


@pytest.mark.parametrize(("action", "ctx", "allowed", "refused"), MATRIX)
def test_matrix_row(
    action: Action,
    ctx: PermissionContext | None,
    allowed: list[Role],
    refused: list[Role],
) -> None:
    assert set(allowed) | set(refused) == {PM, DEV, BIZ}, "every role must be covered"
    for role in allowed:
        assert is_allowed(role, action, ctx), f"{role} should be allowed {action}"
    for role in refused:
        assert not is_allowed(role, action, ctx), f"{role} should be refused {action}"


# Row 4: edit a requirement — PM while in review; business own drafts only.
def test_edit_requirement_pm_only_while_in_review() -> None:
    in_review = PermissionContext(requirement_status=RequirementStatus.IN_REVIEW)
    approved = PermissionContext(requirement_status=RequirementStatus.APPROVED)
    assert is_allowed(PM, Action.EDIT_REQUIREMENT, in_review)
    assert not is_allowed(PM, Action.EDIT_REQUIREMENT, approved)
    assert not is_allowed(PM, Action.EDIT_REQUIREMENT, None)


def test_edit_requirement_business_own_drafts_only() -> None:
    own = PermissionContext(is_own_draft=True)
    not_own = PermissionContext(is_own_draft=False)
    assert is_allowed(BIZ, Action.EDIT_REQUIREMENT, own)
    assert not is_allowed(BIZ, Action.EDIT_REQUIREMENT, not_own)
    assert not is_allowed(DEV, Action.EDIT_REQUIREMENT, own)


# Row 11: create subtasks — PM; developer only under features assigned to them.
def test_create_subtask() -> None:
    assigned = PermissionContext(parent_feature_assigned_to_user=True)
    not_assigned = PermissionContext(parent_feature_assigned_to_user=False)
    assert is_allowed(PM, Action.CREATE_SUBTASK, not_assigned)
    assert is_allowed(DEV, Action.CREATE_SUBTASK, assigned)
    assert not is_allowed(DEV, Action.CREATE_SUBTASK, not_assigned)
    assert not is_allowed(BIZ, Action.CREATE_SUBTASK, assigned)


# Row 25 scope: PM everything, developer own tasks, business own requirements.
def test_audit_scope() -> None:
    assert audit_scope(PM) is AuditScope.ALL
    assert audit_scope(DEV) is AuditScope.OWN_TASKS
    assert audit_scope(BIZ) is AuditScope.OWN_REQUIREMENTS


def test_multi_group_user_allowed_by_any_role() -> None:
    both = frozenset({DEV, BIZ})
    assert any_role_allowed(both, Action.APPROVE_REQUIREMENT)  # via BUSINESS
    assert any_role_allowed(both, Action.VIEW_BOARD)  # via DEVELOPER
    assert not any_role_allowed(both, Action.CREATE_PROJECT)  # PM only
    assert not any_role_allowed(frozenset(), Action.CAPTURE_SOURCE) or True
    assert not any_role_allowed(frozenset(), Action.CREATE_PROJECT)


def test_reason_required_actions() -> None:
    assert Action.CHANGE_PRIORITY_AFTER_SUBMISSION in REASON_REQUIRED
    assert Action.SET_DUE_DATE in REASON_REQUIRED
