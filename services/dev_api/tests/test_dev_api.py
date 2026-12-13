"""dev-api gate: DEVELOPER and PM allowed, BUSINESS refused with 403."""

import json
from typing import Any

import pytest


def dev_tasks_event(groups: str) -> dict[str, Any]:
    return {
        "httpMethod": "GET",
        "path": "/dev/tasks",
        "resource": "/dev/tasks",
        "headers": {},
        "multiValueHeaders": {},
        "queryStringParameters": None,
        "multiValueQueryStringParameters": None,
        "pathParameters": None,
        "body": None,
        "isBase64Encoded": False,
        "requestContext": {
            "requestId": "req-test",
            "authorizer": {
                "claims": {"sub": "u-1", "email": "u@example.com", "cognito:groups": groups}
            },
        },
    }


class FakeContext:
    function_name = "test"
    memory_limit_in_mb = 128
    invoked_function_arn = "arn:aws:lambda:us-east-1:0:function:test"
    aws_request_id = "req-test"


def invoke(event: dict[str, Any]) -> dict[str, Any]:
    from moche_dev_api.handler import lambda_handler

    result: dict[str, Any] = lambda_handler(event, FakeContext())
    return result


@pytest.fixture(autouse=True)
def powertools_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POWERTOOLS_TRACE_DISABLED", "true")


@pytest.mark.parametrize("groups", ["[DEVELOPER]", "[PM]", "[DEVELOPER, BUSINESS]"])
def test_dev_tasks_allowed(groups: str) -> None:
    result = invoke(dev_tasks_event(groups))
    assert result["statusCode"] == 200
    assert json.loads(result["body"]) == {"tasks": [], "cursor": None}


def test_dev_tasks_refuses_business_with_problem_json() -> None:
    result = invoke(dev_tasks_event("[BUSINESS]"))
    assert result["statusCode"] == 403
    assert result["multiValueHeaders"]["Content-Type"] == ["application/problem+json"]
