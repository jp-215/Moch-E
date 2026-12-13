"""pm-api Lambda: shared routes, PM routes (/pm/*) and business routes
(/business/*), assembled from routers. Errors are RFC 7807 problem+json.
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
from moche_common.problems import PROBLEM_CONTENT_TYPE, ProblemError

from moche_pm_api import business_routes, pm_routes, shared_routes

logger = Logger(service="pm-api")
tracer = Tracer(service="pm-api")

cors = CORSConfig(
    allow_origin=os.environ.get("CORS_ORIGIN", "http://localhost:5173"),
    extra_origins=[o for o in os.environ.get("CORS_EXTRA_ORIGINS", "").split(",") if o],
    allow_headers=["Authorization"],
    max_age=300,
)
app = APIGatewayRestResolver(cors=cors)
app.include_router(shared_routes.router)
app.include_router(pm_routes.router)
app.include_router(business_routes.router)


@app.exception_handler(ProblemError)  # type: ignore[untyped-decorator]
def handle_problem(error: ProblemError) -> Response[str]:
    return Response(
        status_code=error.status,
        content_type=PROBLEM_CONTENT_TYPE,
        body=json.dumps(error.to_dict()),
    )


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler
def lambda_handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return app.resolve(event, context)
