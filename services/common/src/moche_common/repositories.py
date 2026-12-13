"""DynamoDB repositories. Phase 1: Projects (memberships + lookups).

Every mutation that matters writes its Activity in the same
`TransactWriteItems` (§5.1) — if the activity write fails, the change fails.
"""

from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from moche_common.activities import new_activity_item
from moche_common.constants import ActivityType, ActorType, Role
from moche_common.models import utc_now_iso
from moche_common.problems import ProblemError

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource


def _transaction_cancelled_on_condition(error: ClientError) -> bool:
    if error.response.get("Error", {}).get("Code") != "TransactionCanceledException":
        return False
    reasons = error.response.get("CancellationReasons", [])
    return any(r.get("Code") == "ConditionalCheckFailed" for r in reasons)


class ProjectsRepository:
    def __init__(
        self,
        dynamodb: "DynamoDBServiceResource",
        projects_table: str,
        activities_table: str,
    ) -> None:
        self._db = dynamodb
        self._projects = dynamodb.Table(projects_table)
        self._projects_table = projects_table
        self._activities_table = activities_table

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        response = self._projects.get_item(Key={"PK": f"PROJECT#{project_id}", "SK": "META"})
        return response.get("Item")

    def get_member(self, project_id: str, user_id: str) -> dict[str, Any] | None:
        response = self._projects.get_item(
            Key={"PK": f"PROJECT#{project_id}", "SK": f"MEMBER#{user_id}"}
        )
        return response.get("Item")

    def list_projects_for_user(self, user_id: str) -> list[dict[str, Any]]:
        """GSI1 (USER#<userId> / PROJECT#<projectId>) lists a user's projects."""
        memberships: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "IndexName": "GSI1",
            "KeyConditionExpression": "GSI1PK = :pk AND begins_with(GSI1SK, :sk)",
            "ExpressionAttributeValues": {":pk": f"USER#{user_id}", ":sk": "PROJECT#"},
        }
        while True:
            response = self._projects.query(**kwargs)
            memberships.extend(response.get("Items", []))
            if "LastEvaluatedKey" not in response:
                break
            kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]

        projects: list[dict[str, Any]] = []
        for member in memberships:
            project_id = str(member["GSI1SK"]).removeprefix("PROJECT#")
            meta = self.get_project(project_id)
            projects.append(
                {
                    "projectId": project_id,
                    "name": meta.get("name", project_id) if meta else project_id,
                    "projectRole": member.get("projectRole", ""),
                }
            )
        return projects

    def add_member(
        self,
        *,
        project_id: str,
        user_id: str,
        email: str,
        name: str,
        project_role: Role,
        invited_by_id: str,
        invited_by_role: Role,
        request_id: str | None,
    ) -> dict[str, Any]:
        """Membership + `member.invited` activity in one transaction."""
        ts = utc_now_iso()
        member: dict[str, Any] = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"MEMBER#{user_id}",
            "GSI1PK": f"USER#{user_id}",
            "GSI1SK": f"PROJECT#{project_id}",
            "userId": user_id,
            "email": email,
            "name": name,
            "projectRole": project_role.value,
            "invitedBy": invited_by_id,
            "version": 1,
            "createdAt": ts,
            "createdBy": invited_by_id,
            "updatedAt": ts,
            "updatedBy": invited_by_id,
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.MEMBER_INVITED,
            actor_id=invited_by_id,
            actor_role=invited_by_role,
            actor_type=ActorType.USER,
            entity_type="MEMBER",
            entity_id=user_id,
            summary=f"Invited {email} to the project as {project_role.value}.",
            after={"email": email, "projectRole": project_role.value},
            request_id=request_id,
        )
        try:
            self._db.meta.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self._projects_table,
                            "Item": member,
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self._activities_table,
                            "Item": activity,
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as error:
            if _transaction_cancelled_on_condition(error):
                raise ProblemError(409, f"{email} is already a member of this project.") from error
            raise
        return member

    def remove_member(
        self,
        *,
        project_id: str,
        user_id: str,
        removed_by_id: str,
        removed_by_role: Role,
        request_id: str | None,
    ) -> None:
        """Membership delete + `member.removed` activity in one transaction."""
        existing = self.get_member(project_id, user_id)
        if existing is None:
            raise ProblemError(404, "That user is not a member of this project.")
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.MEMBER_REMOVED,
            actor_id=removed_by_id,
            actor_role=removed_by_role,
            actor_type=ActorType.USER,
            entity_type="MEMBER",
            entity_id=user_id,
            summary=f"Removed {existing.get('email', user_id)} from the project.",
            before={
                "email": existing.get("email"),
                "projectRole": existing.get("projectRole"),
            },
            request_id=request_id,
        )
        try:
            self._db.meta.client.transact_write_items(
                TransactItems=[
                    {
                        "Delete": {
                            "TableName": self._projects_table,
                            "Key": {"PK": f"PROJECT#{project_id}", "SK": f"MEMBER#{user_id}"},
                            "ConditionExpression": "attribute_exists(SK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self._activities_table,
                            "Item": activity,
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as error:
            if _transaction_cancelled_on_condition(error):
                raise ProblemError(404, "That user is not a member of this project.") from error
            raise
