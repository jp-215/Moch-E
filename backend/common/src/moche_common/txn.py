"""Small helpers for DynamoDB transactions with optimistic locking (§5.1).

Every state change travels with its Activity in one `TransactWriteItems`;
versioned updates are conditional on the version the client read and raise
409 on mismatch.
"""

from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from moche_common.models import utc_now_iso
from moche_common.problems import ProblemError

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource


def put_new(table: str, item: dict[str, Any]) -> dict[str, Any]:
    """Insert-only put (fails the transaction if the item exists)."""
    return {
        "Put": {
            "TableName": table,
            "Item": item,
            "ConditionExpression": "attribute_not_exists(SK)",
        }
    }


def put_any(table: str, item: dict[str, Any]) -> dict[str, Any]:
    return {"Put": {"TableName": table, "Item": item}}


def delete_existing(table: str, key: dict[str, Any]) -> dict[str, Any]:
    return {
        "Delete": {
            "TableName": table,
            "Key": key,
            "ConditionExpression": "attribute_exists(SK)",
        }
    }


def update_versioned(
    table: str,
    key: dict[str, Any],
    sets: dict[str, Any],
    *,
    expected_version: int,
    updated_by: str,
    removes: list[str] | None = None,
) -> dict[str, Any]:
    """Versioned update op: SET fields + version+1, conditional on version."""
    names: dict[str, str] = {"#version": "version"}
    values: dict[str, Any] = {
        ":ev": expected_version,
        ":nv": expected_version + 1,
        ":ua": utc_now_iso(),
        ":ub": updated_by,
    }
    parts = ["#version = :nv", "updatedAt = :ua", "updatedBy = :ub"]
    for i, (field, value) in enumerate(sets.items()):
        names[f"#f{i}"] = field
        values[f":v{i}"] = value
        parts.append(f"#f{i} = :v{i}")
    update_expression = "SET " + ", ".join(parts)
    if removes:
        for i, field in enumerate(removes):
            names[f"#r{i}"] = field
        update_expression += " REMOVE " + ", ".join(f"#r{i}" for i in range(len(removes)))
    return {
        "Update": {
            "TableName": table,
            "Key": key,
            "UpdateExpression": update_expression,
            "ConditionExpression": "#version = :ev",
            "ExpressionAttributeNames": names,
            "ExpressionAttributeValues": values,
        }
    }


def run(
    db: "DynamoDBServiceResource",
    items: list[dict[str, Any]],
    *,
    conflict: ProblemError | None = None,
) -> None:
    """Execute the transaction; map a conditional failure to `conflict`."""
    try:
        db.meta.client.transact_write_items(TransactItems=items)  # type: ignore[arg-type]
    except ClientError as error:
        response = error.response
        if response.get("Error", {}).get("Code") == "TransactionCanceledException" and any(
            r.get("Code") == "ConditionalCheckFailed"
            for r in response.get("CancellationReasons", [])
        ):
            raise (
                conflict
                or ProblemError(409, "The item changed since you read it. Reload and retry.")
            ) from error
        raise
