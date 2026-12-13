"""event-processor: HMAC gate, key parsing, auto-moves, daily digest."""

import hashlib
import hmac
import json
from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from moto import mock_aws

SECRET = "test-webhook-secret"

TABLES: dict[str, int] = {
    "projects": 1,
    "requirements": 2,
    "devtasks": 3,
    "activities": 2,
    "statusreports": 1,
    "sources": 1,
}


def signed(body: str) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()


def github_record(
    event: str, payload: dict[str, Any], *, signature: str | None = None
) -> dict[str, Any]:
    body = json.dumps(payload)
    return {
        "body": body,
        "messageAttributes": {
            "event": {"stringValue": event},
            "signature": {"stringValue": signature or signed(body)},
        },
    }


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    with mock_aws():
        db = boto3.resource("dynamodb", region_name="us-east-1")
        for short, gsis in TABLES.items():
            db.create_table(
                TableName=f"moche-test-{short}",
                KeySchema=[
                    {"AttributeName": "PK", "KeyType": "HASH"},
                    {"AttributeName": "SK", "KeyType": "RANGE"},
                ],
                AttributeDefinitions=[
                    {"AttributeName": attr, "AttributeType": "S"}
                    for attr in (
                        "PK",
                        "SK",
                        *(f"GSI{i}{part}" for i in range(1, gsis + 1) for part in ("PK", "SK")),
                    )
                ],
                GlobalSecondaryIndexes=[
                    {
                        "IndexName": f"GSI{i}",
                        "KeySchema": [
                            {"AttributeName": f"GSI{i}PK", "KeyType": "HASH"},
                            {"AttributeName": f"GSI{i}SK", "KeyType": "RANGE"},
                        ],
                        "Projection": {"ProjectionType": "ALL"},
                    }
                    for i in range(1, gsis + 1)
                ],
                BillingMode="PAY_PER_REQUEST",
            )
        monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
        for short in TABLES:
            monkeypatch.setenv(f"{short.upper()}_TABLE", f"moche-test-{short}")
        monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", SECRET)
        monkeypatch.setenv("POWERTOOLS_TRACE_DISABLED", "true")

        # Seed: project p1 / key CP2, requirement approved, task in review w/ PR.
        projects = db.Table("moche-test-projects")
        projects.put_item(
            Item={
                "PK": "PROJECT#p1",
                "SK": "META",
                "projectId": "p1",
                "name": "Customer Portal v2",
                "key": "CP2",
                "healthThresholds": {},
                "taskCounter": 2,
                "reqCounter": 1,
                "version": 1,
            }
        )
        projects.put_item(Item={"PK": "PROJECTKEY#CP2", "SK": "META", "projectId": "p1"})
        db.Table("moche-test-requirements").put_item(
            Item={
                "PK": "PROJECT#p1",
                "SK": "REQ#CP2-R1",
                "reqKey": "CP2-R1",
                "title": "PDF",
                "status": "IN_DEVELOPMENT",
                "approvedVersion": 1,
                "version": 1,
            }
        )
        db.Table("moche-test-devtasks").put_item(
            Item={
                "PK": "PROJECT#p1",
                "SK": "TASK#CP2-4",
                "taskKey": "CP2-4",
                "type": "SUBTASK",
                "title": "PDF template",
                "parentKey": None,
                "requirementKeys": ["CP2-R1"],
                "assigneeId": "u-dev",
                "status": "IN_PROGRESS",
                "previousStatus": "TODO",
                "dueDateHistory": [],
                "links": {"prs": [], "branches": [], "issues": []},
                "lastActivityAt": "2026-01-01T00:00:00+00:00",
                "version": 1,
                "GSI3PK": "PROJECT#p1#STATUS#IN_PROGRESS",
                "GSI3SK": "9999-12-31",
            }
        )

        import moche_event_processor.handler as handler

        handler.repos.cache_clear()
        handler.webhook_secret.cache_clear()
        handler._project_id_for_key.cache_clear()
        yield handler
        handler.repos.cache_clear()
        handler.webhook_secret.cache_clear()
        handler._project_id_for_key.cache_clear()


def activities(project: str = "p1") -> list[dict[str, Any]]:
    db = boto3.resource("dynamodb", region_name="us-east-1")
    return db.Table("moche-test-activities").query(
        KeyConditionExpression="PK = :pk",
        ExpressionAttributeValues={":pk": f"PROJECT#{project}"},
    )["Items"]


def task(key: str = "CP2-4") -> dict[str, Any]:
    db = boto3.resource("dynamodb", region_name="us-east-1")
    return db.Table("moche-test-devtasks").get_item(Key={"PK": "PROJECT#p1", "SK": f"TASK#{key}"})[
        "Item"
    ]


def test_invalid_signature_is_dropped(env: Any) -> None:
    record = github_record(
        "push", {"ref": "refs/heads/CP2-4-pdf", "commits": []}, signature="sha256=deadbeef"
    )
    env.process_record(record)
    assert activities() == []


def test_push_writes_commit_activities_and_touches_task(env: Any) -> None:
    payload = {
        "ref": "refs/heads/feature/CP2-4-pdf-template",
        "commits": [{"id": "abc123", "message": "CP2-4 render invoice PDF", "url": "https://c/1"}],
    }
    env.process_record(github_record("push", payload))
    acts = activities()
    assert [a["type"] for a in acts] == ["github.commit_pushed"]
    assert acts[0]["actor"]["actorType"] == "GITHUB"
    assert task()["lastActivityAt"] > "2026-01-01"


def test_pr_opened_links_and_moves_to_in_review(env: Any) -> None:
    payload = {
        "action": "opened",
        "pull_request": {
            "html_url": "https://github.com/x/y/pull/7",
            "title": "CP2-4 invoice PDF template",
            "created_at": "2026-12-13T00:00:00Z",
            "head": {"ref": "CP2-4-pdf"},
        },
    }
    env.process_record(github_record("pull_request", payload))
    t = task()
    assert t["status"] == "IN_REVIEW"
    assert t["links"]["prs"][0]["url"] == "https://github.com/x/y/pull/7"
    types = {a["type"] for a in activities()}
    assert "github.pr_opened" in types
    assert "task.status_changed" in types


def test_pr_merged_completes_task_when_all_prs_merged(env: Any) -> None:
    opened = {
        "action": "opened",
        "pull_request": {
            "html_url": "https://github.com/x/y/pull/7",
            "title": "CP2-4 invoice PDF template",
            "created_at": "2026-12-13T00:00:00Z",
            "head": {"ref": "CP2-4-pdf"},
        },
    }
    env.process_record(github_record("pull_request", opened))
    merged = {
        "action": "closed",
        "pull_request": {
            "html_url": "https://github.com/x/y/pull/7",
            "title": "CP2-4 invoice PDF template",
            "merged": True,
            "merged_at": "2026-12-14T00:00:00Z",
            "head": {"ref": "CP2-4-pdf"},
        },
    }
    env.process_record(github_record("pull_request", merged))
    t = task()
    assert t["status"] == "DONE"
    assert t["links"]["prs"][0]["mergedAt"] == "2026-12-14T00:00:00Z"
    types = [a["type"] for a in activities()]
    assert "github.pr_merged" in types


def test_review_submitted_records_activity_and_reviewed_at(env: Any) -> None:
    opened = {
        "action": "opened",
        "pull_request": {
            "html_url": "https://github.com/x/y/pull/7",
            "title": "CP2-4 invoice PDF template",
            "created_at": "2026-12-13T00:00:00Z",
            "head": {"ref": "CP2-4-pdf"},
        },
    }
    env.process_record(github_record("pull_request", opened))
    review = {
        "pull_request": opened["pull_request"],
        "review": {"state": "approved", "submitted_at": "2026-12-13T12:00:00Z"},
    }
    env.process_record(github_record("pull_request_review", review))
    assert task()["links"]["prs"][0]["reviewedAt"] == "2026-12-13T12:00:00Z"
    assert "github.pr_review_submitted" in {a["type"] for a in activities()}


def test_daily_digest_drafts_report_per_project(env: Any) -> None:
    env.process_record({"body": json.dumps({"kind": "daily_digest"}), "messageAttributes": {}})
    db = boto3.resource("dynamodb", region_name="us-east-1")
    reports = db.Table("moche-test-statusreports").query(
        KeyConditionExpression="PK = :pk",
        ExpressionAttributeValues={":pk": "PROJECT#p1"},
    )["Items"]
    assert len(reports) == 1
    assert reports[0]["status"] == "DRAFT"
    assert reports[0]["type"] == "DAILY"
    assert "inProgress" in dict(reports[0]["content"])  # type: ignore[arg-type]
