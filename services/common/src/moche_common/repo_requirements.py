"""Requirements repository (§5.2, §8): lifecycle, immutable version
snapshots, validations (in-app and verbal), and change requests.
"""

from typing import TYPE_CHECKING, Any

from ulid import ULID

from moche_common import txn
from moche_common.activities import new_activity_item
from moche_common.constants import ActivityType, ActorType, RequirementStatus, Role
from moche_common.models import utc_now_iso
from moche_common.problems import ProblemError
from moche_common.repositories import audited
from moche_common.rules_requirements import (
    RequirementFacts,
    RuleViolation,
    check_requirement_transition,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource

SNAPSHOT_FIELDS = (
    "title",
    "description",
    "acceptanceCriteria",
    "priority",
    "epicId",
    "sourceIds",
    "businessOwnerId",
)


def _status_gsi(project_id: str, status: str) -> str:
    return f"PROJECT#{project_id}#STATUS#{status}"


class RequirementsRepository:
    def __init__(
        self,
        dynamodb: "DynamoDBServiceResource",
        requirements_table: str,
        activities_table: str,
    ) -> None:
        self._db = dynamodb
        self._table = dynamodb.Table(requirements_table)
        self._table_name = requirements_table
        self._activities_table = activities_table

    # ----------------------------------------------------------------- read

    def get(self, project_id: str, req_key: str) -> dict[str, Any] | None:
        response = self._table.get_item(Key={"PK": f"PROJECT#{project_id}", "SK": f"REQ#{req_key}"})
        return response.get("Item")

    def require(self, project_id: str, req_key: str) -> dict[str, Any]:
        item = self.get(project_id, req_key)
        if item is None:
            raise ProblemError(404, f"Requirement {req_key} not found.")
        return item

    def list_all(self, project_id: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :sk)",
            "ExpressionAttributeValues": {":pk": f"PROJECT#{project_id}", ":sk": "REQ#"},
        }
        while True:
            response = self._table.query(**kwargs)
            items.extend(response.get("Items", []))
            if "LastEvaluatedKey" not in response:
                break
            kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
        # Top-level requirement SKs are exactly REQ#<key>.
        return [i for i in items if str(i["SK"]).count("#") == 1]

    def list_by_status(self, project_id: str, status: str) -> list[dict[str, Any]]:
        response = self._table.query(
            IndexName="GSI1",
            KeyConditionExpression="GSI1PK = :pk",
            ExpressionAttributeValues={":pk": _status_gsi(project_id, status)},
        )
        return list(response.get("Items", []))

    def list_children(self, project_id: str, req_key: str, kind: str) -> list[dict[str, Any]]:
        """kind: 'V', 'VAL' or 'CR'."""
        response = self._table.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk)",
            ExpressionAttributeValues={
                ":pk": f"PROJECT#{project_id}",
                ":sk": f"REQ#{req_key}#{kind}#",
            },
        )
        return list(response.get("Items", []))

    def list_by_epic(self, project_id: str, epic_id: str) -> list[dict[str, Any]]:
        response = self._table.query(
            IndexName="GSI2",
            KeyConditionExpression="GSI2PK = :pk",
            ExpressionAttributeValues={":pk": f"EPIC#{epic_id}"},
        )
        return list(response.get("Items", []))

    # --------------------------------------------------------------- create

    def create(
        self,
        *,
        project_id: str,
        req_key: str,
        title: str,
        description: str,
        proposed_priority: str | None,
        source_ids: list[str],
        author_id: str,
        author_role: Role,
        business_owner_id: str | None,
        submit_now: bool,
        request_id: str | None,
    ) -> dict[str, Any]:
        if not title.strip() or not description.strip():
            raise ProblemError(400, "A title and a description are required.")
        if len(source_ids) < 1:
            raise ProblemError(400, "Every requirement must cite at least one source (§5.5).")
        status = (RequirementStatus.SUBMITTED if submit_now else RequirementStatus.DRAFT).value
        now = utc_now_iso()
        item: dict[str, Any] = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"REQ#{req_key}",
            "GSI1PK": _status_gsi(project_id, status),
            "GSI1SK": now,
            "reqKey": req_key,
            "title": title,
            "description": description,
            "acceptanceCriteria": [],
            "priority": None,
            "proposedPriority": proposed_priority,
            "status": status,
            "epicId": None,
            "authorId": author_id,
            "businessOwnerId": business_owner_id or author_id,
            "sourceIds": source_ids,
            "currentVersion": 1,
            "approvedVersion": 0,
            "validationMethod": None,
            "changePending": False,
            "statusBeforeChange": None,
            **audited(author_id, now),
        }
        activities = [
            new_activity_item(
                project_id=project_id,
                activity_type=ActivityType.REQUIREMENT_DRAFTED,
                actor_id=author_id,
                actor_role=author_role,
                actor_type=ActorType.USER,
                entity_type="REQUIREMENT",
                entity_id=req_key,
                summary=f"Drafted requirement {req_key}: {title}.",
                after={"title": title, "status": status},
                source_ids=source_ids,
                request_id=request_id,
            )
        ]
        if submit_now:
            activities.append(
                new_activity_item(
                    project_id=project_id,
                    activity_type=ActivityType.REQUIREMENT_SUBMITTED,
                    actor_id=author_id,
                    actor_role=author_role,
                    actor_type=ActorType.USER,
                    entity_type="REQUIREMENT",
                    entity_id=req_key,
                    summary=f"Submitted requirement {req_key}.",
                    source_ids=source_ids,
                    request_id=request_id,
                )
            )
        txn.run(
            self._db,
            [txn.put_new(self._table_name, item)]
            + [txn.put_new(self._activities_table, a) for a in activities],
            conflict=ProblemError(409, f"Requirement {req_key} already exists."),
        )
        return item

    # --------------------------------------------------------------- update

    def update_fields(
        self,
        *,
        project_id: str,
        req_key: str,
        sets: dict[str, Any],
        expected_version: int,
        actor_id: str,
        actor_role: Role,
        before: dict[str, Any],
        request_id: str | None,
    ) -> None:
        sets = {**sets, "GSI1SK": utc_now_iso()}
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.REQUIREMENT_UPDATED,
            actor_id=actor_id,
            actor_role=actor_role,
            actor_type=ActorType.USER,
            entity_type="REQUIREMENT",
            entity_id=req_key,
            summary=f"Updated requirement {req_key}.",
            before=before,
            after={k: v for k, v in sets.items() if k != "GSI1SK"},
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._table_name,
                    {"PK": f"PROJECT#{project_id}", "SK": f"REQ#{req_key}"},
                    sets,
                    expected_version=expected_version,
                    updated_by=actor_id,
                ),
                txn.put_new(self._activities_table, activity),
            ],
        )

    # ----------------------------------------------------------- transition

    def transition(
        self,
        *,
        project_id: str,
        req_key: str,
        action: str,
        actor_id: str,
        actor_role: Role | None,
        actor_type: ActorType = ActorType.USER,
        expected_version: int | None = None,
        reason: str | None = None,
        note: str | None = None,
        validation_method: str = "IN_APP",
        verbal: dict[str, Any] | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        req = self.require(project_id, req_key)
        facts = RequirementFacts(
            status=RequirementStatus(req["status"]),
            actor_role=actor_role,
            is_author=req.get("authorId") == actor_id,
            has_title=bool(str(req.get("title", "")).strip()),
            has_description=bool(str(req.get("description", "")).strip()),
            source_count=len(req.get("sourceIds") or []),
            acceptance_criteria_count=len(req.get("acceptanceCriteria") or []),
            has_priority=bool(req.get("priority")),
            has_epic=bool(req.get("epicId")),
            priority_changed_from_proposed=bool(
                req.get("proposedPriority")
                and req.get("priority")
                and req["priority"] != req["proposedPriority"]
            ),
            reason=reason,
            note=note,
            validation_method=validation_method,
        )
        plan = check_requirement_transition(action, facts)
        now = utc_now_iso()
        version = expected_version if expected_version is not None else int(req["version"])
        sets: dict[str, Any] = {
            "status": plan.new_status.value,
            "GSI1PK": _status_gsi(project_id, plan.new_status.value),
            "GSI1SK": now,
        }
        ops: list[dict[str, Any]] = []
        role_for_log = actor_role

        if action == "approve":
            new_version_number = int(req.get("approvedVersion", 0)) + 1
            sets["approvedVersion"] = new_version_number
            sets["validationMethod"] = validation_method
            # A change-request approval returns to the pre-change status.
            if req.get("changePending") and req.get("statusBeforeChange") in (
                RequirementStatus.IN_DEVELOPMENT.value,
            ):
                sets["status"] = RequirementStatus.IN_DEVELOPMENT.value
                sets["GSI1PK"] = _status_gsi(project_id, sets["status"])
            sets["changePending"] = False
            sets["statusBeforeChange"] = None
            snapshot = {
                "PK": f"PROJECT#{project_id}",
                "SK": f"REQ#{req_key}#V#{new_version_number:04d}",
                "reqKey": req_key,
                "versionNumber": new_version_number,
                "approvedAt": now,
                "approvedBy": actor_id,
                "validationMethod": validation_method,
                **{f: req.get(f) for f in SNAPSHOT_FIELDS},
            }
            ops.append(txn.put_new(self._table_name, snapshot))
            validation = {
                "PK": f"PROJECT#{project_id}",
                "SK": f"REQ#{req_key}#VAL#{now}",
                "reqKey": req_key,
                "validator": (verbal or {}).get("who") or actor_id,
                "validatorUserId": (verbal or {}).get("businessUserId")
                or (actor_id if validation_method == "IN_APP" else None),
                "decision": "APPROVED",
                "method": validation_method,
                "note": (verbal or {}).get("note") or note,
                "where": (verbal or {}).get("where"),
                "when": (verbal or {}).get("when") or now,
                "sourceId": (verbal or {}).get("sourceId"),
                "confirmedAt": now if validation_method == "IN_APP" else None,
                "recordedBy": actor_id,
            }
            ops.append(txn.put_new(self._table_name, validation))

        # Open change requests are marked applied when the new version lands.
        if action == "approve" and req.get("changePending"):
            for cr in self.list_children(project_id, req_key, "CR"):
                if cr.get("status") == "OPEN":
                    ops.append(
                        {
                            "Update": {
                                "TableName": self._table_name,
                                "Key": {"PK": cr["PK"], "SK": cr["SK"]},
                                "UpdateExpression": "SET #s = :applied",
                                "ExpressionAttributeNames": {"#s": "status"},
                                "ExpressionAttributeValues": {":applied": "APPLIED"},
                            }
                        }
                    )

        summaries = {
            "submit": f"Submitted requirement {req_key}.",
            "start_review": f"Started review of {req_key}.",
            "send_for_validation": f"Sent {req_key} for business validation.",
            "approve": (
                f"Recorded verbal validation of {req_key} by "
                f"{(verbal or {}).get('who', 'the business')}."
                if validation_method == "VERBAL"
                else f"Approved {req_key} (v{sets.get('approvedVersion', '?')})."
            ),
            "request_changes": f"Requested changes on {req_key}: {note}",
            "reject": f"Rejected {req_key}: {reason}",
            "withdraw": f"Withdrew {req_key}.",
            "start_development": f"{req_key} moved to IN_DEVELOPMENT (first task started).",
            "mark_shipped": f"Marked {req_key} shipped.",
        }
        activities = [
            new_activity_item(
                project_id=project_id,
                activity_type=plan.activity,
                actor_id=actor_id,
                actor_role=role_for_log,
                actor_type=actor_type,
                entity_type="REQUIREMENT",
                entity_id=req_key,
                summary=summaries.get(action, f"{action} on {req_key}."),
                before={"status": req["status"]},
                after={"status": sets["status"]},
                reason=reason,
                request_id=request_id,
            )
        ]
        for extra in plan.extra_activities:
            detail = (
                f"Created approved version v{sets.get('approvedVersion')} of {req_key}."
                if extra is ActivityType.REQUIREMENT_VERSION_CREATED
                else f"Priority of {req_key} set to {req.get('priority')} "
                f"(business proposed {req.get('proposedPriority')})."
            )
            activities.append(
                new_activity_item(
                    project_id=project_id,
                    activity_type=extra,
                    actor_id=actor_id,
                    actor_role=role_for_log,
                    actor_type=actor_type,
                    entity_type="REQUIREMENT",
                    entity_id=req_key,
                    summary=detail,
                    reason=reason if extra is ActivityType.REQUIREMENT_PRIORITY_CHANGED else None,
                    request_id=request_id,
                )
            )

        txn.run(
            self._db,
            [
                txn.update_versioned(
                    self._table_name,
                    {"PK": f"PROJECT#{project_id}", "SK": f"REQ#{req_key}"},
                    sets,
                    expected_version=version,
                    updated_by=actor_id,
                ),
                *ops,
                *[txn.put_new(self._activities_table, a) for a in activities],
            ],
        )
        return {**req, **sets, "version": version + 1}

    # ------------------------------------------------------ change requests

    def create_change_request(
        self,
        *,
        project_id: str,
        req_key: str,
        description: str,
        reason: str,
        requested_by: str,
        requester_role: Role,
        request_id: str | None,
    ) -> dict[str, Any]:
        req = self.require(project_id, req_key)
        approved_like = {
            RequirementStatus.APPROVED.value,
            RequirementStatus.IN_DEVELOPMENT.value,
        }
        if req["status"] not in approved_like:
            raise RuleViolation(
                "Change requests apply to approved requirements; edit the draft instead."
            )
        if not description.strip() or not reason.strip():
            raise ProblemError(400, "A description and a reason are required.")
        cr_id = str(ULID())
        now = utc_now_iso()
        cr = {
            "PK": f"PROJECT#{project_id}",
            "SK": f"REQ#{req_key}#CR#{cr_id}",
            "crId": cr_id,
            "reqKey": req_key,
            "description": description,
            "reason": reason,
            "requestedBy": requested_by,
            "status": "OPEN",
            "createdAt": now,
        }
        sets = {
            "changePending": True,
            "statusBeforeChange": req["status"],
            "status": RequirementStatus.IN_REVIEW.value,
            "GSI1PK": _status_gsi(project_id, RequirementStatus.IN_REVIEW.value),
            "GSI1SK": now,
        }
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.REQUIREMENT_CHANGE_REQUESTED,
            actor_id=requested_by,
            actor_role=requester_role,
            actor_type=ActorType.USER,
            entity_type="REQUIREMENT",
            entity_id=req_key,
            summary=f"Change requested on {req_key}: {description}",
            reason=reason,
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                txn.put_new(self._table_name, cr),
                txn.update_versioned(
                    self._table_name,
                    {"PK": f"PROJECT#{project_id}", "SK": f"REQ#{req_key}"},
                    sets,
                    expected_version=int(req["version"]),
                    updated_by=requested_by,
                ),
                txn.put_new(self._activities_table, activity),
            ],
        )
        return cr

    # ----------------------------------------------------- verbal confirm

    def confirm_verbal(
        self,
        *,
        project_id: str,
        req_key: str,
        user_id: str,
        request_id: str | None,
    ) -> None:
        validations = self.list_children(project_id, req_key, "VAL")
        pending = [
            v for v in validations if v.get("method") == "VERBAL" and not v.get("confirmedAt")
        ]
        if not pending:
            raise ProblemError(404, "No unconfirmed verbal validation on this requirement.")
        target = sorted(pending, key=lambda v: str(v["SK"]))[-1]
        now = utc_now_iso()
        activity = new_activity_item(
            project_id=project_id,
            activity_type=ActivityType.REQUIREMENT_VERBAL_VALIDATION_CONFIRMED,
            actor_id=user_id,
            actor_role=Role.BUSINESS,
            actor_type=ActorType.USER,
            entity_type="REQUIREMENT",
            entity_id=req_key,
            summary=f"Confirmed the verbal validation of {req_key} in the app.",
            request_id=request_id,
        )
        txn.run(
            self._db,
            [
                {
                    "Update": {
                        "TableName": self._table_name,
                        "Key": {"PK": target["PK"], "SK": target["SK"]},
                        "UpdateExpression": "SET confirmedAt = :now, confirmedBy = :user",
                        "ConditionExpression": (
                            "attribute_not_exists(confirmedAt) OR confirmedAt = :null"
                        ),
                        "ExpressionAttributeValues": {
                            ":now": now,
                            ":user": user_id,
                            ":null": None,
                        },
                    }
                },
                txn.put_new(self._activities_table, activity),
            ],
            conflict=ProblemError(409, "This verbal validation was already confirmed."),
        )
