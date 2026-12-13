"""Phase-0 stub. HMAC verification and event handling arrive in Phase 4."""

from typing import Any

from aws_lambda_powertools import Logger

logger = Logger(service="event-processor")


@logger.inject_lambda_context
def lambda_handler(event: dict[str, Any], context: Any) -> None:
    logger.info("event-processor stub invoked", records=len(event.get("Records", [])))
