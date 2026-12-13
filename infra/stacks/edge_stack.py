"""Edge stack shell. Phase 7 adds Route 53, ACM, CloudFront, and AWS WAF."""

import aws_cdk as cdk
from aws_cdk import aws_ssm as ssm
from constructs import Construct

from stacks.config import EnvConfig


class EdgeStack(cdk.Stack):
    def __init__(
        self, scope: Construct, construct_id: str, *, cfg: EnvConfig, **kwargs: object
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        ssm.StringParameter(
            self,
            "Placeholder",
            parameter_name=f"/moche/{cfg.name}/edge/placeholder",
            string_value="phase-0-shell",
        )
