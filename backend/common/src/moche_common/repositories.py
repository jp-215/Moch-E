"""Projects repository: projects, key locks, members, epics, counters (§8).

Every mutation writes its Activity in the same `TransactWriteItems` (§5.1).
"""

from typing import TYPE_CHECKING, Any

from ulid import ULID

from moche_common import txn
from moche_common.activities import new_activity_item
from moche_common.constants import (
    DEFAULT_HEALTH_THRESHOLDS,
    ActivityType,
    ActorType,
    Role,
)
from moche_common.models import utc_now_iso
from moche_common.problems import ProblemError

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource


def audited(actor_id: str, ts: str | None = None) -> dict[str, Any]:
    now = ts or utc_now_iso()
    return {
        "version": 1,
        "createdAt": now,
        "createdBy": actor_id,
        "updatedAt": now,
        "updatedBy": actor_id,
    }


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

    # ------------------------------------------------------------- projects

    def create_project(
        self,
        *,
        name: str,
        key: str,
        description: str,
        timezone: str,
        creator_id: str,
        creator_email: str,
        creator_name: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        project_id = str(ULID())
        meta: dict[str, Any] = {
            "PK": f"PROJECT#{project_id}",
            "SK": "META",
            "projectId": project_id,
            "name": name,
            "key": key,
            "description": description,
            "timezone": timezone or "America/Los_Angeles",
            "healthThresholds": dict(DEFAULT_HEALTH_THRESHOLDS),
            "taskCounter": 0,
            "reqCounter": 0,
            **audited(creator_id),
        }
        key_lock = {"PK": f"PROJECTKEY#{key}", "SK": "META", "projectId": project_id}
        member = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"MEMBER#{creator_id}",
            "GSI1PK": f"USER#{creator_id}",
            "GSI1SK": f"PROJECT#{project_id}",
            "userId": creator_id,
            "email": creator_email,
            "name": creator_name,
            "projectRole": Role.PM.value,
            "invitedBy": creator_id,
            **audited(creator_id),
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.PROJECT_CREATED,
            actor_id=creator_id,
            actor_role=Role.PM,
            actor_type=ActorType.USER,
            entity_type="PROJECT",
            entity_id=project_id,
            summary=f"Created project {name} ({key}).",
            after={"name": name, "key": key},
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.put_new(self._projects_table, meta),
                txn.put_new(self._projects_table, key_lock),
                txn.put_new(self._projects_table, member),
                txn.put_new(self._activities_table, activity),
            ],
            conflict=ProblemError(409, f"The project key {key!r} is already taken."),
        )
        return meta

    def update_project(
        self,
        project_id: str,
        sets: dict[str, Any],
        *,
        expected_version: int,
        actor_id: str,
        actor_role: Role,
        before: dict[str, Any],
        request_id: str | None,
    ) -> None:
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.PROJECT_UPDATED,
            actor_id=actor_id,
            actor_role=actor_role,
            actor_type=ActorType.USER,
            entity_type="PROJECT",
            entity_id=project_id,
            summary="Updated project settings.",
            before=before,
            after=sets,
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._projects_table,
                    {"PK": f"PROJECT#{project_id}", "SK": "META"},
                    sets,
                    expected_version=expected_version,
                    updated_by=actor_id,
                ),
                txn.put_new(self._activities_table, activity),
            ],
        )

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        response = self._projects.get_item(Key={"PK": f"PROJECT#{project_id}", "SK": "META"})
        return response.get("Item")

    def next_counter(self, project_id: str, counter: str) -> int:
        """Atomically increment taskCounter/reqCounter and return the value."""
        response = self._projects.update_item(
            Key={"PK": f"PROJECT#{project_id}", "SK": "META"},
            UpdateExpression="ADD #c :one",
            ExpressionAttributeNames={"#c": counter},
            ExpressionAttributeValues={":one": 1},
            ConditionExpression="attribute_exists(SK)",
            ReturnValues="UPDATED_NEW",
        )
        return int(response["Attributes"][counter])  # type: ignore[arg-type]

    # -------------------------------------------------------------- members

    def get_member(self, project_id: str, user_id: str) -> dict[str, Any] | None:
        response = self._projects.get_item(
            Key={"PK": f"PROJECT#{project_id}", "SK": f"MEMBER#{user_id}"}
        )
        return response.get("Item")

    def list_members(self, project_id: str) -> list[dict[str, Any]]:
        response = self._projects.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk)",
            ExpressionAttributeValues={":pk": f"PROJECT#{project_id}", ":sk": "MEMBER#"},
        )
        return list(response.get("Items", []))

    def list_projects_for_user(self, user_id: str) -> list[dict[str, Any]]:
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
                    "key": meta.get("key", "") if meta else "",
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
            **audited(invited_by_id),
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
        txn.run(
            self._db,
            [
                txn.put_new(self._projects_table, member),
                txn.put_new(self._activities_table, activity),
            ],
            conflict=ProblemError(409, f"{email} is already a member of this project."),
        )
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
        txn.run(
            self._db,
            [
                txn.delete_existing(
                    self._projects_table,
                    {"PK": f"PROJECT#{project_id}", "SK": f"MEMBER#{user_id}"},
                ),
                txn.put_new(self._activities_table, activity),
            ],
            conflict=ProblemError(404, "That user is not a member of this project."),
        )

    # ---------------------------------------------------------------- epics

    def create_epic(
        self,
        *,
        project_id: str,
        title: str,
        description: str,
        target_date: str | None,
        owner_id: str | None,
        actor_id: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        epic_id = str(ULID())
        epic: dict[str, Any] = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"EPIC#{epic_id}",
            "epicId": epic_id,
            "title": title,
            "description": description,
            "status": "OPEN",
            "targetDate": target_date,
            "ownerId": owner_id,
            **audited(actor_id),
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.EPIC_CREATED,
            actor_id=actor_id,
            actor_role=Role.PM,
            actor_type=ActorType.USER,
            entity_type="EPIC",
            entity_id=epic_id,
            summary=f"Created epic {title}.",
            after={"title": title},
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.put_new(self._projects_table, epic),
                txn.put_new(self._activities_table, activity),
            ],
        )
        return epic

    def update_epic(
        self,
        *,
        project_id: str,
        epic_id: str,
        sets: dict[str, Any],
        expected_version: int,
        actor_id: str,
        before: dict[str, Any],
        request_id: str | None,
    ) -> None:
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.EPIC_UPDATED,
            actor_id=actor_id,
            actor_role=Role.PM,
            actor_type=ActorType.USER,
            entity_type="EPIC",
            entity_id=epic_id,
            summary="Updated the epic.",
            before=before,
            after=sets,
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._projects_table,
                    {"PK": f"PROJECT#{project_id}", "SK": f"EPIC#{epic_id}"},
                    sets,
                    expected_version=expected_version,
                    updated_by=actor_id,
                ),
                txn.put_new(self._activities_table, activity),
            ],
        )

    def get_epic(self, project_id: str, epic_id: str) -> dict[str, Any] | None:
        response = self._projects.get_item(
            Key={"PK": f"PROJECT#{project_id}", "SK": f"EPIC#{epic_id}"}
        )
        return response.get("Item")

    def list_epics(self, project_id: str) -> list[dict[str, Any]]:
        response = self._projects.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk)",
            ExpressionAttributeValues={":pk": f"PROJECT#{project_id}", ":sk": "EPIC#"},
        )
        return list(response.get("Items", []))
