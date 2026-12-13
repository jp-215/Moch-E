"""StatusReports repository (§5.4, §8): draft → published → acknowledged."""

from typing import TYPE_CHECKING, Any

from ulid import ULID

from moche_common import txn
from moche_common.activities import new_activity_item
from moche_common.constants import ActivityType, ActorType, ReportStatus, ReportType, Role
from moche_common.models import utc_now_iso
from moche_common.problems import ProblemError

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource


def _status_gsi(project_id: str, status: str) -> str:
    return f"PROJECT#{project_id}#STATUS#{status}"


class ReportsRepository:
    def __init__(
        self,
        dynamodb: "DynamoDBServiceResource",
        reports_table: str,
        activities_table: str,
    ) -> None:
        self._db = dynamodb
        self._table = dynamodb.Table(reports_table)
        self._table_name = reports_table
        self._activities_table = activities_table

    def get(self, project_id: str, report_id: str) -> dict[str, Any] | None:
        response = self._table.get_item(
            Key={"PK": f"PROJECT#{project_id}", "SK": f"REPORT#{report_id}"}
        )
        return response.get("Item")

    def require(self, project_id: str, report_id: str) -> dict[str, Any]:
        item = self.get(project_id, report_id)
        if item is None:
            raise ProblemError(404, "Report not found.")
        return item

    def list_by_status(self, project_id: str, status: str) -> list[dict[str, Any]]:
        response = self._table.query(
            IndexName="GSI1",
            KeyConditionExpression="GSI1PK = :pk",
            ExpressionAttributeValues={":pk": _status_gsi(project_id, status)},
            ScanIndexForward=False,
        )
        return list(response.get("Items", []))

    def list_acks(self, project_id: str, report_id: str) -> list[dict[str, Any]]:
        response = self._table.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk)",
            ExpressionAttributeValues={
                ":pk": f"PROJECT#{project_id}",
                ":sk": f"REPORT#{report_id}#ACK#",
            },
        )
        return list(response.get("Items", []))

    def draft(
        self,
        *,
        project_id: str,
        report_type: ReportType,
        period_start: str,
        period_end: str,
        content: dict[str, Any],
        generated_by: str,
        actor_type: ActorType,
        supersedes: str | None,
        request_id: str | None,
    ) -> dict[str, Any]:
        report_id = str(ULID())
        now = utc_now_iso()
        item: dict[str, Any] = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"REPORT#{report_id}",
            "GSI1PK": _status_gsi(project_id, ReportStatus.DRAFT.value),
            "GSI1SK": period_start,
            "reportId": report_id,
            "type": report_type.value,
            "periodStart": period_start,
            "periodEnd": period_end,
            "status": ReportStatus.DRAFT.value,
            "content": content,
            "generatedBy": generated_by,
            "publishedBy": None,
            "publishedAt": None,
            "supersedes": supersedes,
            "version": 1,
            "createdAt": now,
            "createdBy": generated_by,
            "updatedAt": now,
            "updatedBy": generated_by,
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.REPORT_DRAFTED,
            actor_id=generated_by,
            actor_role=Role.PM if actor_type is ActorType.USER else None,
            actor_type=actor_type,
            entity_type="REPORT",
            entity_id=report_id,
            summary=f"Drafted a {report_type.value.lower()} status report.",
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

    def update_draft(
        self,
        *,
        project_id: str,
        report_id: str,
        content: dict[str, Any],
        expected_version: int,
        actor_id: str,
        request_id: str | None,
    ) -> None:
        report = self.require(project_id, report_id)
        if report["status"] != ReportStatus.DRAFT.value:
            raise ProblemError(409, "Published reports can't be edited (§5.4).")
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.REPORT_DRAFTED,
            actor_id=actor_id,
            actor_role=Role.PM,
            actor_type=ActorType.USER,
            entity_type="REPORT",
            entity_id=report_id,
            summary="Edited the draft status report.",
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._table_name,
                    {"PK": f"PROJECT#{project_id}", "SK": f"REPORT#{report_id}"},
                    {"content": content},
                    expected_version=expected_version,
                    updated_by=actor_id,
                ),
                txn.put_new(self._activities_table, activity),
            ],
        )

    def publish(
        self,
        *,
        project_id: str,
        report_id: str,
        expected_version: int,
        actor_id: str,
        request_id: str | None,
    ) -> None:
        report = self.require(project_id, report_id)
        if report["status"] != ReportStatus.DRAFT.value:
            raise ProblemError(409, "Only a draft can be published.")
        now = utc_now_iso()
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.REPORT_PUBLISHED,
            actor_id=actor_id,
            actor_role=Role.PM,
            actor_type=ActorType.USER,
            entity_type="REPORT",
            entity_id=report_id,
            summary="Published the status report to the business.",
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._table_name,
                    {"PK": f"PROJECT#{project_id}", "SK": f"REPORT#{report_id}"},
                    {
                        "status": ReportStatus.PUBLISHED.value,
                        "GSI1PK": _status_gsi(project_id, ReportStatus.PUBLISHED.value),
                        "publishedBy": actor_id,
                        "publishedAt": now,
                    },
                    expected_version=expected_version,
                    updated_by=actor_id,
                ),
                txn.put_new(self._activities_table, activity),
            ],
        )

    def acknowledge(
        self,
        *,
        project_id: str,
        report_id: str,
        user_id: str,
        comment: str | None,
        request_id: str | None,
    ) -> None:
        report = self.require(project_id, report_id)
        if report["status"] != ReportStatus.PUBLISHED.value:
            raise ProblemError(409, "Only published reports can be acknowledged.")
        now = utc_now_iso()
        ack = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"REPORT#{report_id}#ACK#{user_id}",
            "reportId": report_id,
            "userId": user_id,
            "acknowledgedAt": now,
            "comment": comment,
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.REPORT_ACKNOWLEDGED,
            actor_id=user_id,
            actor_role=Role.BUSINESS,
            actor_type=ActorType.USER,
            entity_type="REPORT",
            entity_id=report_id,
            summary="Acknowledged the status report.",
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.put_new(self._table_name, ack),
                txn.put_new(self._activities_table, activity),
            ],
            conflict=ProblemError(409, "You already acknowledged this report."),
        )
