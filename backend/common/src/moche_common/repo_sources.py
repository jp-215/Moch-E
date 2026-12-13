"""Sources repository (§5.5, §8): immutable captured evidence."""

from typing import TYPE_CHECKING, Any

from ulid import ULID

from moche_common import txn
from moche_common.activities import new_activity_item
from moche_common.constants import (
    MAX_SOURCE_CONTENT_BYTES,
    ActivityType,
    ActorType,
    Role,
    SourceType,
)
from moche_common.models import utc_now_iso
from moche_common.problems import ProblemError

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource


class SourcesRepository:
    def __init__(
        self,
        dynamodb: "DynamoDBServiceResource",
        sources_table: str,
        activities_table: str,
    ) -> None:
        self._db = dynamodb
        self._table = dynamodb.Table(sources_table)
        self._table_name = sources_table
        self._activities_table = activities_table

    def capture(
        self,
        *,
        project_id: str,
        source_type: SourceType,
        title: str,
        occurred_at: str | None,
        content: str,
        participants: list[str],
        decisions: list[str],
        action_items: list[str],
        fields: dict[str, Any],
        supersedes: str | None,
        captured_by: str,
        captured_by_role: Role,
        request_id: str | None,
    ) -> dict[str, Any]:
        if not title.strip():
            raise ProblemError(400, "A title is required.")
        if len(content.encode()) > MAX_SOURCE_CONTENT_BYTES:
            raise ProblemError(400, "Source content is limited to 50 KB (§5.5).")
        source_id = str(ULID())
        now = utc_now_iso()
        occurred = occurred_at or now
        item: dict[str, Any] = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"SRC#{source_id}",
            "GSI1PK": f"PROJECT#{project_id}#TYPE#{source_type.value}",
            "GSI1SK": occurred,
            "sourceId": source_id,
            "type": source_type.value,
            "title": title,
            "occurredAt": occurred,
            "capturedBy": captured_by,
            "participants": participants,
            "content": content,
            "decisions": decisions,
            "actionItems": action_items,
            "fields": fields,
            "linkedEntities": [],
            "supersedes": supersedes,
            "createdAt": now,
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.SOURCE_CAPTURED,
            actor_id=captured_by,
            actor_role=captured_by_role,
            actor_type=ActorType.USER,
            entity_type="SOURCE",
            entity_id=source_id,
            summary=f"Captured {source_type.value.replace('_', ' ').lower()}: {title}.",
            after={"type": source_type.value, "title": title},
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.put_new(self._table_name, item),
                txn.put_new(self._activities_table, activity),
            ],
        )
        return item

    def get(self, project_id: str, source_id: str) -> dict[str, Any] | None:
        response = self._table.get_item(
            Key={"PK": f"PROJECT#{project_id}", "SK": f"SRC#{source_id}"}
        )
        return response.get("Item")

    def list_project(self, project_id: str, source_type: str | None = None) -> list[dict[str, Any]]:
        if source_type:
            response = self._table.query(
                IndexName="GSI1",
                KeyConditionExpression="GSI1PK = :pk",
                ExpressionAttributeValues={":pk": f"PROJECT#{project_id}#TYPE#{source_type}"},
                ScanIndexForward=False,
            )
        else:
            response = self._table.query(
                KeyConditionExpression="PK = :pk AND begins_with(SK, :sk)",
                ExpressionAttributeValues={":pk": f"PROJECT#{project_id}", ":sk": "SRC#"},
                ScanIndexForward=False,
            )
        return list(response.get("Items", []))

    def ensure_exist(self, project_id: str, source_ids: list[str]) -> None:
        for source_id in source_ids:
            if self.get(project_id, source_id) is None:
                raise ProblemError(400, f"Source {source_id} does not exist in this project.")
