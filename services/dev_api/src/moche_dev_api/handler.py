"""dev-api: /dev/* routes for developers and PMs (§9.2).

Phase 1 ships the role gate and the "my tasks" skeleton; real task data
arrives in Phase 3.
"""

import json
import os
from typing import Any

from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.event_handler import (
    APIGatewayRestResolver,
    CORSConfig,
    Response,
)
from aws_lambda_powertools.utilities.typing import LambdaContext
from moche_common.auth import auth_from_event, require_group
from moche_common.constants import Role
from moche_common.problems import PROBLEM_CONTENT_TYPE, ProblemError

logger = Logger(service="dev-api")
tracer = Tracer(service="dev-api")

cors = CORSConfig(
    allow_origin=os.environ.get("CORS_ORIGIN", "http://localhost:5173"),
    extra_origins=[o for o in os.environ.get("CORS_EXTRA_ORIGINS", "").split(",") if o],
    allow_headers=["Authorization"],
    max_age=300,
)
app = APIGatewayRestResolver(cors=cors)


@app.exception_handler(ProblemError)  # type: ignore[untyped-decorator]
def handle_problem(error: ProblemError) -> Response[str]:
    return Response(
        status_code=error.status,
        content_type=PROBLEM_CONTENT_TYPE,
        body=json.dumps(error.to_dict()),
    )


@app.get("/dev/tasks")
def my_tasks() -> dict[str, Any]:
    auth = auth_from_event(app.current_event.raw_event)
    require_group(auth, Role.DEVELOPER, Role.PM)
    # Real tasks (DevTasks GSI1 by assignee) arrive in Phase 3.
    return {"tasks": [], "cursor": None}


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler
def lambda_handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return app.resolve(event, context)
