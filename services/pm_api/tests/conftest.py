"""Shared fixtures: moto-backed tables, a Cognito pool, and event helpers."""

from collections.abc import Callable, Iterator
from typing import Any

import boto3
import pytest
from moto import mock_aws

PROJECTS = "moche-test-projects"
ACTIVITIES = "moche-test-activities"

EventBuilder = Callable[..., dict[str, Any]]
Invoker = Callable[[dict[str, Any]], dict[str, Any]]


class _FakeContext:
    function_name = "test"
    memory_limit_in_mb = 128
    invoked_function_arn = "arn:aws:lambda:us-east-1:0:function:test"
    aws_request_id = "req-test"


@pytest.fixture()
def make_event() -> EventBuilder:
    def build(
        method: str,
        path: str,
        *,
        sub: str = "u-1",
        email: str = "user@example.com",
        groups: str = "",
        body: str | None = None,
    ) -> dict[str, Any]:
        return {
            "httpMethod": method,
            "path": path,
            "resource": path,
            "headers": {"Content-Type": "application/json"},
            "multiValueHeaders": {},
            "queryStringParameters": None,
            "multiValueQueryStringParameters": None,
            "pathParameters": None,
            "body": body,
            "isBase64Encoded": False,
            "requestContext": {
                "requestId": "req-test",
                "authorizer": {"claims": {"sub": sub, "email": email, "cognito:groups": groups}},
            },
        }

    return build


@pytest.fixture()
def aws_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, str]]:
    with mock_aws():
        db = boto3.resource("dynamodb", region_name="us-east-1")
        for name, gsis in ((PROJECTS, 1), (ACTIVITIES, 2)):
            db.create_table(
                TableName=name,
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
        idp = boto3.client("cognito-idp", region_name="us-east-1")
        pool_id = idp.create_user_pool(PoolName="moche-test")["UserPool"]["Id"]
        for group in ("PM", "DEVELOPER", "BUSINESS"):
            idp.create_group(UserPoolId=pool_id, GroupName=group)

        monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
        monkeypatch.setenv("PROJECTS_TABLE", PROJECTS)
        monkeypatch.setenv("ACTIVITIES_TABLE", ACTIVITIES)
        monkeypatch.setenv("USER_POOL_ID", pool_id)
        monkeypatch.setenv("POWERTOOLS_TRACE_DISABLED", "true")

        from moche_pm_api import handler

        handler.get_repo.cache_clear()
        handler.get_cognito.cache_clear()
        yield {"pool_id": pool_id}
        handler.get_repo.cache_clear()
        handler.get_cognito.cache_clear()


@pytest.fixture()
def invoke(aws_env: dict[str, str]) -> Invoker:
    from moche_pm_api.handler import lambda_handler

    def call(event: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = lambda_handler(event, _FakeContext())
        return result

    return call


@pytest.fixture()
def seeded_project(aws_env: dict[str, str]) -> dict[str, str]:
    """Project p1 with the PM (sub 'u-pm') as a member."""
    db = boto3.resource("dynamodb", region_name="us-east-1")
    db.Table(PROJECTS).put_item(
        Item={"PK": "PROJECT#p1", "SK": "META", "name": "Customer Portal v2", "key": "CP2"}
    )
    db.Table(PROJECTS).put_item(
        Item={
            "PK": "PROJECT#p1",
            "SK": "MEMBER#u-pm",
            "GSI1PK": "USER#u-pm",
            "GSI1SK": "PROJECT#p1",
            "userId": "u-pm",
            "email": "pm@example.com",
            "projectRole": "PM",
        }
    )
    return aws_env
