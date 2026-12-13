"""Base Pydantic models shared by every service.

Every mutable item carries optimistic-locking and audit fields (§8 conventions).
Domain models (Requirement, DevTask, ...) are added in later phases.
"""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    """ISO-8601 UTC timestamp, the format used across all tables."""
    return datetime.now(UTC).isoformat()


class AuditedItem(BaseModel):
    """Fields every item that can change must carry (§8)."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=1, ge=1)
    createdAt: str
    createdBy: str
    updatedAt: str
    updatedBy: str


class Problem(BaseModel):
    """RFC 7807 problem+json error body (§9.1)."""

    model_config = ConfigDict(extra="allow")

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
