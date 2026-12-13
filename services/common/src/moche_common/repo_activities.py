"""Activities repository (§5.1, §8): append-only reads + standalone appends.

Writes from API handlers travel inside the mutation's transaction; the event
processor appends standalone activities here.
"""

from typing import TYPE_CHECKING, Any

from moche_common import txn

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource


class ActivitiesRepository:
    def __init__(self, dynamodb: "DynamoDBServiceResource", activities_table: str) -> None:
        self._db = dynamodb
        self._table = dynamodb.Table(activities_table)
        self._table_name = activities_table

    def append(self, activity: dict[str, Any]) -> None:
        txn.run(self._db, [txn.put_new(self._table_name, activity)])

    def list_project(
        self,
        project_id: str,
        *,
        limit: int = 100,
        cursor: dict[str, Any] | None = None,
        newest_first: bool = True,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :sk)",
            "ExpressionAttributeValues": {":pk": f"PROJECT#{project_id}", ":sk": "ACT#"},
            "ScanIndexForward": not newest_first,
            "Limit": max(1, min(limit, 200)),
        }
        if cursor:
            kwargs["ExclusiveStartKey"] = cursor
        response = self._table.query(**kwargs)
        return list(response.get("Items", [])), response.get("LastEvaluatedKey")

    def list_entity(
        self, entity_type: str, entity_id: str, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        response = self._table.query(
            IndexName="GSI1",
            KeyConditionExpression="GSI1PK = :pk",
            ExpressionAttributeValues={":pk": f"ENTITY#{entity_type}#{entity_id}"},
            ScanIndexForward=False,
            Limit=max(1, min(limit, 200)),
        )
        return list(response.get("Items", []))

    def list_actor(self, user_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        response = self._table.query(
            IndexName="GSI2",
            KeyConditionExpression="GSI2PK = :pk",
            ExpressionAttributeValues={":pk": f"ACTOR#{user_id}"},
            ScanIndexForward=False,
            Limit=max(1, min(limit, 200)),
        )
        return list(response.get("Items", []))
