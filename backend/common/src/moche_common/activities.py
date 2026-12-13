"""Activity items for the append-only audit trail (§5.1, §8).

Builders only in Phase 1: handlers put these items inside the same
`TransactWriteItems` as the change they describe. The richer activity writer
(before/after diffs across every entity) grows with Phase 2.
"""

from typing import Any

from ulid import ULID

from moche_common.constants import ActivityType, ActorType, Role
from moche_common.models import utc_now_iso


def new_activity_item(
    *,
    project_id: str,
    activity_type: ActivityType,
    actor_id: str,
    actor_role: Role | None,
    actor_type: ActorType,
    entity_type: str,
    entity_id: str,
    summary: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
    source_ids: list[str] | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    ts = utc_now_iso()
    activity_id = str(ULID())
    item: dict[str, Any] = {
        "PK": f"PROJECT#{project_id}",
        "SK": f"ACT#{ts}#{activity_id}",
        "GSI1PK": f"ENTITY#{entity_type}#{entity_id}",
        "GSI1SK": ts,
        "GSI2PK": f"ACTOR#{actor_id}",
        "GSI2SK": ts,
        "activityId": activity_id,
        "type": activity_type.value,
        "actor": {
            "id": actor_id,
            "role": actor_role.value if actor_role else None,
            "actorType": actor_type.value,
        },
        "entity": {"type": entity_type, "id": entity_id},
        "summary": summary,
        "createdAt": ts,
    }
    if before is not None:
        item["before"] = before
    if after is not None:
        item["after"] = after
    if reason is not None:
        item["reason"] = reason
    if source_ids:
        item["sourceIds"] = source_ids
    if request_id is not None:
        item["requestId"] = request_id
    return item
