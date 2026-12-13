"""Domain constants from the Moch-E build brief (§4, §5, §8).

These enums are the single vocabulary shared by the rules engine, the
repositories, and the API models. Keep them in sync with the brief.
"""

from enum import StrEnum


class Role(StrEnum):
    """Cognito groups (§4)."""

    PM = "PM"
    DEVELOPER = "DEVELOPER"
    BUSINESS = "BUSINESS"


class ActorType(StrEnum):
    """Who performed an activity (§5.1)."""

    USER = "USER"
    SYSTEM = "SYSTEM"
    GITHUB = "GITHUB"
    MESH = "MESH"


class RequirementStatus(StrEnum):
    """Requirement lifecycle states (§5.2)."""

    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    IN_REVIEW = "IN_REVIEW"
    PENDING_VALIDATION = "PENDING_VALIDATION"
    APPROVED = "APPROVED"
    IN_DEVELOPMENT = "IN_DEVELOPMENT"
    SHIPPED = "SHIPPED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class Priority(StrEnum):
    """MoSCoW priority (§5.2)."""

    MUST = "MUST"
    SHOULD = "SHOULD"
    COULD = "COULD"
    WONT = "WONT"


class ValidationMethod(StrEnum):
    IN_APP = "IN_APP"
    VERBAL = "VERBAL"


class TaskStatus(StrEnum):
    """Task states (§5.3)."""

    BACKLOG = "BACKLOG"
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    IN_REVIEW = "IN_REVIEW"
    BLOCKED = "BLOCKED"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class TaskType(StrEnum):
    FEATURE = "FEATURE"
    SUBTASK = "SUBTASK"
    BUG = "BUG"
    CHORE = "CHORE"


class BlockerNeededFrom(StrEnum):
    PM = "PM"
    BUSINESS = "BUSINESS"
    EXTERNAL = "EXTERNAL"
    DEV = "DEV"


class HealthFlag(StrEnum):
    """Delay and risk flags (§6.1)."""

    OVERDUE = "OVERDUE"
    AT_RISK = "AT_RISK"
    STALE = "STALE"
    BLOCKED_TOO_LONG = "BLOCKED_TOO_LONG"
    SLIPPED = "SLIPPED"
    PR_WAITING = "PR_WAITING"


class EpicHealth(StrEnum):
    RED = "RED"
    AMBER = "AMBER"
    GREEN = "GREEN"


class SourceType(StrEnum):
    """Evidence types (§5.5)."""

    MEETING_NOTES = "MEETING_NOTES"
    EMAIL = "EMAIL"
    CHAT_EXCERPT = "CHAT_EXCERPT"
    BOARD_SNAPSHOT = "BOARD_SNAPSHOT"
    DOCUMENT_NOTE = "DOCUMENT_NOTE"
    VERBAL_VALIDATION = "VERBAL_VALIDATION"


class ReportType(StrEnum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    ON_DEMAND = "ON_DEMAND"


class ReportStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


class ActivityType(StrEnum):
    """Append-only audit trail vocabulary (§8, Activities)."""

    # Projects
    PROJECT_CREATED = "project.created"
    PROJECT_UPDATED = "project.updated"  # §9.2 PATCH project (extends the §8 list)
    MEMBER_INVITED = "member.invited"
    MEMBER_REMOVED = "member.removed"
    EPIC_CREATED = "epic.created"
    EPIC_UPDATED = "epic.updated"
    # Requirements
    REQUIREMENT_DRAFTED = "requirement.drafted"
    REQUIREMENT_SUBMITTED = "requirement.submitted"
    REQUIREMENT_UPDATED = "requirement.updated"
    REQUIREMENT_REVIEW_STARTED = "requirement.review_started"
    REQUIREMENT_SENT_FOR_VALIDATION = "requirement.sent_for_validation"
    REQUIREMENT_VALIDATED = "requirement.validated"
    REQUIREMENT_CHANGES_REQUESTED = "requirement.changes_requested"
    REQUIREMENT_VERBAL_VALIDATION_RECORDED = "requirement.verbal_validation_recorded"
    REQUIREMENT_VERBAL_VALIDATION_CONFIRMED = "requirement.verbal_validation_confirmed"
    REQUIREMENT_REJECTED = "requirement.rejected"
    REQUIREMENT_WITHDRAWN = "requirement.withdrawn"
    REQUIREMENT_CHANGE_REQUESTED = "requirement.change_requested"
    REQUIREMENT_VERSION_CREATED = "requirement.version_created"
    REQUIREMENT_PRIORITY_CHANGED = "requirement.priority_changed"
    REQUIREMENT_SHIPPED = "requirement.shipped"
    # Tasks and blockers
    TASK_CREATED = "task.created"
    TASK_ASSIGNED = "task.assigned"
    TASK_STATUS_CHANGED = "task.status_changed"
    TASK_DUE_DATE_CHANGED = "task.due_date_changed"
    TASK_UPDATE_POSTED = "task.update_posted"
    TASK_REQUIREMENT_LINKS_CHANGED = "task.requirement_links_changed"
    TASK_CANCELLED = "task.cancelled"
    TASK_REOPENED = "task.reopened"
    BLOCKER_RAISED = "blocker.raised"
    BLOCKER_RESOLVED = "blocker.resolved"
    # GitHub
    GITHUB_COMMIT_PUSHED = "github.commit_pushed"
    GITHUB_PR_OPENED = "github.pr_opened"
    GITHUB_PR_REVIEW_SUBMITTED = "github.pr_review_submitted"
    GITHUB_PR_MERGED = "github.pr_merged"
    GITHUB_PR_CLOSED = "github.pr_closed"
    # Sources and reports
    SOURCE_CAPTURED = "source.captured"
    REPORT_DRAFTED = "report.drafted"
    REPORT_PUBLISHED = "report.published"
    REPORT_ACKNOWLEDGED = "report.acknowledged"
    # Overrides
    OVERRIDE_APPLIED = "override.applied"


# Default health thresholds, configurable per project (§6.1)
DEFAULT_HEALTH_THRESHOLDS = {
    "atRiskDays": 3,
    "staleDays": 3,
    "blockedTooLongDays": 2,
    "prWaitingDays": 2,
    "recentWindowDays": 14,
}

# Source content cap (§5.5)
MAX_SOURCE_CONTENT_BYTES = 50 * 1024
