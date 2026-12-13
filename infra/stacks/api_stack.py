"""API stack shell. Phase 1 adds API Gateway (REST) with the Cognito
authorizer, the pm-api and dev-api Lambdas, and ECR-backed images.
"""

import aws_cdk as cdk
from aws_cdk import aws_ssm as ssm
from constructs import Construct

from stacks.config import EnvConfig


class ApiStack(cdk.Stack):
    def __init__(
        self, scope: Construct, construct_id: str, *, cfg: EnvConfig, **kwargs: object
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        ssm.StringParameter(
            self,
            "Placeholder",
            parameter_name=f"/moche/{cfg.name}/api/placeholder",
            string_value="phase-0-shell",
        )
