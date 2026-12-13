"""DevTasks repository (§5.3, §8): tasks, updates, blockers, links, due dates."""

from typing import TYPE_CHECKING, Any

from ulid import ULID

from moche_common import txn
from moche_common.activities import new_activity_item
from moche_common.constants import (
    ActivityType,
    ActorType,
    BlockerNeededFrom,
    Role,
    TaskStatus,
    TaskType,
)
from moche_common.models import utc_now_iso
from moche_common.problems import ProblemError
from moche_common.repositories import audited
from moche_common.rules_tasks import TaskFacts, check_task_transition

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource


def _gsi_keys(project_id: str, task: dict[str, Any]) -> dict[str, Any]:
    keys: dict[str, Any] = {
        "GSI3PK": f"PROJECT#{project_id}#STATUS#{task['status']}",
        "GSI3SK": task.get("dueDate") or "9999-12-31",
    }
    if task.get("assigneeId"):
        keys["GSI1PK"] = f"USER#{task['assigneeId']}"
        keys["GSI1SK"] = f"{task['status']}#{task.get('dueDate') or '9999-12-31'}"
    if task.get("epicId"):
        keys["GSI2PK"] = f"EPIC#{task['epicId']}"
        keys["GSI2SK"] = f"TASK#{task['taskKey']}"
    return keys


class TasksRepository:
    def __init__(
        self,
        dynamodb: "DynamoDBServiceResource",
        tasks_table: str,
        activities_table: str,
    ) -> None:
        self._db = dynamodb
        self._table = dynamodb.Table(tasks_table)
        self._table_name = tasks_table
        self._activities_table = activities_table

    # ----------------------------------------------------------------- read

    def get(self, project_id: str, task_key: str) -> dict[str, Any] | None:
        response = self._table.get_item(
            Key={"PK": f"PROJECT#{project_id}", "SK": f"TASK#{task_key}"}
        )
        return response.get("Item")

    def require(self, project_id: str, task_key: str) -> dict[str, Any]:
        item = self.get(project_id, task_key)
        if item is None:
            raise ProblemError(404, f"Task {task_key} not found.")
        return item

    def list_project(self, project_id: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :sk)",
            "ExpressionAttributeValues": {":pk": f"PROJECT#{project_id}", ":sk": "TASK#"},
        }
        while True:
            response = self._table.query(**kwargs)
            items.extend(response.get("Items", []))
            if "LastEvaluatedKey" not in response:
                break
            kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
        return [i for i in items if str(i["SK"]).count("#") == 1]

    def list_project_items(self, project_id: str) -> list[dict[str, Any]]:
        """All TASK#-prefixed items (tasks, updates, blockers) in one sweep."""
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :sk)",
            "ExpressionAttributeValues": {":pk": f"PROJECT#{project_id}", ":sk": "TASK#"},
        }
        while True:
            response = self._table.query(**kwargs)
            items.extend(response.get("Items", []))
            if "LastEvaluatedKey" not in response:
                break
            kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
        return items

    def list_for_assignee(self, user_id: str, status: str | None = None) -> list[dict[str, Any]]:
        kwargs: dict[str, Any] = {
            "IndexName": "GSI1",
            "KeyConditionExpression": "GSI1PK = :pk",
            "ExpressionAttributeValues": {":pk": f"USER#{user_id}"},
        }
        if status:
            kwargs["KeyConditionExpression"] += " AND begins_with(GSI1SK, :sk)"
            kwargs["ExpressionAttributeValues"][":sk"] = f"{status}#"
        response = self._table.query(**kwargs)
        return list(response.get("Items", []))

    def list_by_epic(self, epic_id: str) -> list[dict[str, Any]]:
        response = self._table.query(
            IndexName="GSI2",
            KeyConditionExpression="GSI2PK = :pk",
            ExpressionAttributeValues={":pk": f"EPIC#{epic_id}"},
        )
        return list(response.get("Items", []))

    def list_children(self, project_id: str, task_key: str, kind: str) -> list[dict[str, Any]]:
        """kind: 'UPD' or 'BLK'."""
        response = self._table.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk)",
            ExpressionAttributeValues={
                ":pk": f"PROJECT#{project_id}",
                ":sk": f"TASK#{task_key}#{kind}#",
            },
        )
        return list(response.get("Items", []))

    def open_blockers(self, project_id: str, task_key: str) -> list[dict[str, Any]]:
        return [
            b for b in self.list_children(project_id, task_key, "BLK") if not b.get("resolvedAt")
        ]

    # --------------------------------------------------------------- create

    def create(
        self,
        *,
        project_id: str,
        task_key: str,
        task_type: TaskType,
        title: str,
        description: str,
        parent_key: str | None,
        epic_id: str | None,
        requirement_keys: list[str],
        assignee_id: str | None,
        priority: str | None,
        estimate: str | None,
        due_date: str | None,
        actor_id: str,
        actor_role: Role,
        request_id: str | None,
    ) -> dict[str, Any]:
        if not title.strip():
            raise ProblemError(400, "A title is required.")
        now = utc_now_iso()
        task: dict[str, Any] = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"TASK#{task_key}",
            "taskKey": task_key,
            "type": task_type.value,
            "title": title,
            "description": description,
            "parentKey": parent_key,
            "epicId": epic_id,
            "requirementKeys": requirement_keys,
            "assigneeId": assignee_id,
            "status": TaskStatus.BACKLOG.value,
            "previousStatus": None,
            "priority": priority,
            "estimate": estimate,
            "dueDate": due_date,
            "dueDateHistory": [],
            "links": {"prs": [], "branches": [], "issues": []},
            "scopeChangePending": False,
            "lastActivityAt": now,
            **audited(actor_id, now),
        }
        task.update(_gsi_keys(project_id, task))
        activities = [
            new_activity_item(
                project_id=project_id,
                activity_type=ActivityType.TASK_CREATED,
                actor_id=actor_id,
                actor_role=actor_role,
                actor_type=ActorType.USER,
                entity_type="TASK",
                entity_id=task_key,
                summary=f"Created {task_type.value.lower()} {task_key}: {title}.",
                after={"type": task_type.value, "title": title},
                request_id=request_id,
            )
        ]
        if assignee_id:
            activities.append(
                new_activity_item(
                    project_id=project_id,
                    activity_type=ActivityType.TASK_ASSIGNED,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    actor_type=ActorType.USER,
                    entity_type="TASK",
                    entity_id=task_key,
                    summary=f"Assigned {task_key}.",
                    after={"assigneeId": assignee_id},
                    request_id=request_id,
                )
            )
        txn.run(
            self._db,
            [txn.put_new(self._table_name, task)]
            + [txn.put_new(self._activities_table, a) for a in activities],
            conflict=ProblemError(409, f"Task {task_key} already exists."),
        )
        return task

    # --------------------------------------------------------------- update

    def update_fields(
        self,
        *,
        project_id: str,
        task_key: str,
        sets: dict[str, Any],
        expected_version: int,
        actor_id: str,
        actor_role: Role | None,
        actor_type: ActorType = ActorType.USER,
        activity_type: ActivityType = ActivityType.TASK_ASSIGNED,
        summary: str,
        before: dict[str, Any] | None = None,
        reason: str | None = None,
        extra_ops: list[dict[str, Any]] | None = None,
        extra_activities: list[dict[str, Any]] | None = None,
        request_id: str | None = None,
    ) -> None:
        task = self.require(project_id, task_key)
        merged = {**task, **sets}
        sets = {**sets, **_gsi_keys(project_id, merged), "lastActivityAt": utc_now_iso()}
        activity = new_activity_item(
            project_id=project_id,
            activity_type=activity_type,
            actor_id=actor_id,
            actor_role=actor_role,
            actor_type=actor_type,
            entity_type="TASK",
            entity_id=task_key,
            summary=summary,
            before=before,
            after={k: v for k, v in sets.items() if not k.startswith("GSI")},
            reason=reason,
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._table_name,
                    {"PK": f"PROJECT#{project_id}", "SK": f"TASK#{task_key}"},
                    sets,
                    expected_version=expected_version,
                    updated_by=actor_id,
                ),
                *(extra_ops or []),
                txn.put_new(self._activities_table, activity),
                *[txn.put_new(self._activities_table, a) for a in (extra_activities or [])],
            ],
        )

    # ----------------------------------------------------------- transition

    def transition(
        self,
        *,
        project_id: str,
        task_key: str,
        target: TaskStatus,
        actor_id: str,
        actor_role: Role | None,
        actor_type: ActorType = ActorType.USER,
        traces_to_approved: bool,
        is_override: bool = False,
        reason: str | None = None,
        expected_version: int | None = None,
        request_id: str | None = None,
    ) -> tuple[dict[str, Any], list[str]]:
        task = self.require(project_id, task_key)
        prs = (task.get("links") or {}).get("prs") or []
        facts = TaskFacts(
            status=TaskStatus(task["status"]),
            target=target,
            actor_role=actor_role,
            is_assignee=task.get("assigneeId") == actor_id,
            task_type=TaskType(task["type"]),
            traces_to_approved=traces_to_approved,
            linked_pr_count=len(prs),
            all_linked_prs_merged=bool(prs) and all(p.get("mergedAt") for p in prs),
            open_blocker_count=len(self.open_blockers(project_id, task_key)),
            is_override=is_override,
            reason=reason,
        )
        plan = check_task_transition(facts)
        version = expected_version if expected_version is not None else int(task["version"])
        sets: dict[str, Any] = {
            "status": plan.new_status.value,
            "previousStatus": task["status"],
        }
        merged = {**task, **sets}
        sets.update(_gsi_keys(project_id, merged))
        sets["lastActivityAt"] = utc_now_iso()

        activities = []
        for act_type in plan.activities:
            activities.append(
                new_activity_item(
                    project_id=project_id,
                    activity_type=act_type,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    actor_type=actor_type,
                    entity_type="TASK",
                    entity_id=task_key,
                    summary=(
                        f"Override: moved {task_key} {task['status']} → {target.value}."
                        if act_type is ActivityType.OVERRIDE_APPLIED
                        else f"Moved {task_key} {task['status']} → {target.value}."
                    ),
                    before={"status": task["status"]},
                    after={"status": target.value},
                    reason=reason,
                    request_id=request_id,
                )
            )
        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._table_name,
                    {"PK": f"PROJECT#{project_id}", "SK": f"TASK#{task_key}"},
                    sets,
                    expected_version=version,
                    updated_by=actor_id,
                ),
                *[txn.put_new(self._activities_table, a) for a in activities],
            ],
        )
        return {**task, **sets, "version": version + 1}, plan.warnings

    # ------------------------------------------------------------ due dates

    def change_due_date(
        self,
        *,
        project_id: str,
        task_key: str,
        new_due_date: str,
        reason: str,
        actor_id: str,
        expected_version: int,
        request_id: str | None,
    ) -> None:
        if not reason.strip():
            raise ProblemError(400, "Changing a due date requires a reason (§5.3).")
        task = self.require(project_id, task_key)
        now = utc_now_iso()
        history = list(task.get("dueDateHistory") or [])
        history.append(
            {
                "from": task.get("dueDate"),
                "to": new_due_date,
                "reason": reason,
                "changedBy": actor_id,
                "changedAt": now,
            }
        )
        self.update_fields(
            project_id=project_id,
            task_key=task_key,
            sets={"dueDate": new_due_date, "dueDateHistory": history},
            expected_version=expected_version,
            actor_id=actor_id,
            actor_role=Role.PM,
            activity_type=ActivityType.TASK_DUE_DATE_CHANGED,
            summary=f"Due date of {task_key} moved to {new_due_date}: {reason}",
            before={"dueDate": task.get("dueDate")},
            reason=reason,
            request_id=request_id,
        )

    # -------------------------------------------------------------- updates

    def post_update(
        self,
        *,
        project_id: str,
        task_key: str,
        text: str,
        percent_complete: int | None,
        next_steps: str | None,
        risks: str | None,
        author_id: str,
        author_role: Role,
        request_id: str | None,
    ) -> dict[str, Any]:
        if not text.strip():
            raise ProblemError(400, "Update text is required.")
        task = self.require(project_id, task_key)
        now = utc_now_iso()
        update = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"TASK#{task_key}#UPD#{now}",
            "taskKey": task_key,
            "authorId": author_id,
            "text": text,
            "percentComplete": percent_complete,
            "nextSteps": next_steps,
            "risks": risks,
            "createdAt": now,
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.TASK_UPDATE_POSTED,
            actor_id=author_id,
            actor_role=author_role,
            actor_type=ActorType.USER,
            entity_type="TASK",
            entity_id=task_key,
            summary=f"Update on {task_key}: {text[:140]}",
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.put_new(self._table_name, update),
                {
                    "Update": {
                        "TableName": self._table_name,
                        "Key": {"PK": task["PK"], "SK": task["SK"]},
                        "UpdateExpression": "SET lastActivityAt = :now",
                        "ExpressionAttributeValues": {":now": now},
                    }
                },
                txn.put_new(self._activities_table, activity),
            ],
        )
        return update

    # ------------------------------------------------------------- blockers

    def raise_blocker(
        self,
        *,
        project_id: str,
        task_key: str,
        description: str,
        severity: str,
        needed_from: BlockerNeededFrom,
        raised_by: str,
        raised_by_role: Role,
        request_id: str | None,
    ) -> dict[str, Any]:
        if not description.strip():
            raise ProblemError(400, "A blocker needs a description.")
        task = self.require(project_id, task_key)
        if task["status"] in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value):
            raise ProblemError(409, "Cannot block a finished task.")
        blocker_id = str(ULID())
        now = utc_now_iso()
        blocker = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"TASK#{task_key}#BLK#{blocker_id}",
            "blockerId": blocker_id,
            "taskKey": task_key,
            "description": description,
            "severity": severity,
            "neededFrom": needed_from.value,
            "raisedBy": raised_by,
            "raisedAt": now,
            "resolvedBy": None,
            "resolvedAt": None,
            "resolution": None,
        }
        already_blocked = task["status"] == TaskStatus.BLOCKED.value
        sets: dict[str, Any] = {}
        if not already_blocked:
            sets = {"status": TaskStatus.BLOCKED.value, "previousStatus": task["status"]}
        merged = {**task, **sets}
        sets.update(_gsi_keys(project_id, merged))
        sets["lastActivityAt"] = now
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.BLOCKER_RAISED,
            actor_id=raised_by,
            actor_role=raised_by_role,
            actor_type=ActorType.USER,
            entity_type="TASK",
            entity_id=task_key,
            summary=f"Blocker on {task_key}: {description} (needed from {needed_from.value}).",
            after={"severity": severity, "neededFrom": needed_from.value},
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.put_new(self._table_name, blocker),
                txn.update_versioned(
                    self._table_name,
                    {"PK": task["PK"], "SK": task["SK"]},
                    sets,
                    expected_version=int(task["version"]),
                    updated_by=raised_by,
                ),
                txn.put_new(self._activities_table, activity),
            ],
        )
        return blocker

    def resolve_blocker(
        self,
        *,
        project_id: str,
        task_key: str,
        blocker_id: str,
        resolution: str,
        resolved_by: str,
        resolved_by_role: Role,
        request_id: str | None,
    ) -> dict[str, Any]:
        task = self.require(project_id, task_key)
        blockers = self.list_children(project_id, task_key, "BLK")
        target = next((b for b in blockers if b["blockerId"] == blocker_id), None)
        if target is None:
            raise ProblemError(404, "Blocker not found.")
        if target.get("resolvedAt"):
            raise ProblemError(409, "This blocker is already resolved.")
        now = utc_now_iso()
        remaining_open = [
            b for b in blockers if not b.get("resolvedAt") and b["blockerId"] != blocker_id
        ]
        sets: dict[str, Any] = {}
        if not remaining_open and task["status"] == TaskStatus.BLOCKED.value:
            restored = task.get("previousStatus") or TaskStatus.TODO.value
            sets = {"status": restored, "previousStatus": TaskStatus.BLOCKED.value}
        merged = {**task, **sets}
        sets.update(_gsi_keys(project_id, merged))
        sets["lastActivityAt"] = now
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.BLOCKER_RESOLVED,
            actor_id=resolved_by,
            actor_role=resolved_by_role,
            actor_type=ActorType.USER,
            entity_type="TASK",
            entity_id=task_key,
            summary=f"Resolved blocker on {task_key}: {resolution}",
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                {
                    "Update": {
                        "TableName": self._table_name,
                        "Key": {"PK": target["PK"], "SK": target["SK"]},
                        "UpdateExpression": (
                            "SET resolvedAt = :now, resolvedBy = :by, resolution = :res"
                        ),
                        "ConditionExpression": (
                            "attribute_not_exists(resolvedAt) OR resolvedAt = :null"
                        ),
                        "ExpressionAttributeValues": {
                            ":now": now,
                            ":by": resolved_by,
                            ":res": resolution,
                            ":null": None,
                        },
                    }
                },
                txn.update_versioned(
                    self._table_name,
                    {"PK": task["PK"], "SK": task["SK"]},
                    sets,
                    expected_version=int(task["version"]),
                    updated_by=resolved_by,
                ),
                txn.put_new(self._activities_table, activity),
            ],
            conflict=ProblemError(409, "The blocker or task changed; reload and retry."),
        )
        return {**target, "resolvedAt": now, "resolvedBy": resolved_by, "resolution": resolution}

    # ----------------------------------------------------------------- links

    def add_link(
        self,
        *,
        project_id: str,
        task_key: str,
        kind: str,  # prs | branches | issues
        link: dict[str, Any],
        actor_id: str,
        actor_role: Role | None,
        actor_type: ActorType = ActorType.USER,
        request_id: str | None,
    ) -> None:
        task = self.require(project_id, task_key)
        links = {k: list(v) for k, v in (task.get("links") or {}).items()}
        links.setdefault(kind, [])
        identifier = link.get("url") or link.get("name")
        if any((entry.get("url") or entry.get("name")) == identifier for entry in links[kind]):
            return
        links[kind] = [*links[kind], link]
        self.update_fields(
            project_id=project_id,
            task_key=task_key,
            sets={"links": links},
            expected_version=int(task["version"]),
            actor_id=actor_id,
            actor_role=actor_role,
            actor_type=actor_type,
            activity_type=ActivityType.TASK_REQUIREMENT_LINKS_CHANGED,
            summary=f"Linked {kind[:-1] if kind.endswith('s') else kind} to {task_key}.",
            before={"links": task.get("links")},
            request_id=request_id,
        )
