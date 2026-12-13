"""Phase-0 stub. Routes, auth, and rules arrive in Phase 1+."""

from typing import Any

from aws_lambda_powertools import Logger

logger = Logger(service="dev-api")


@logger.inject_lambda_context
def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    return {
        "statusCode": 501,
        "headers": {"Content-Type": "application/problem+json"},
        "body": '{"type":"about:blank","title":"Not Implemented","status":501}',
    }
