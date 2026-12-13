"""Observability stack shell. Later phases add CloudWatch dashboards and
alarms (API 5xx, Lambda errors/throttles, p95 latency, DLQ depth, invalid
webhook signatures) and CloudTrail.
"""

import aws_cdk as cdk
from aws_cdk import aws_ssm as ssm
from constructs import Construct

from stacks.config import EnvConfig


class ObservabilityStack(cdk.Stack):
    def __init__(
        self, scope: Construct, construct_id: str, *, cfg: EnvConfig, **kwargs: object
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        ssm.StringParameter(
            self,
            "Placeholder",
            parameter_name=f"/moche/{cfg.name}/observability/placeholder",
            string_value="phase-0-shell",
        )
