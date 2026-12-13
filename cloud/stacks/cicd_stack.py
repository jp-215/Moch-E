"""CI/CD stack (§13): GitHub Actions authenticates with OIDC — no keys.

Account-level singletons (provider + deploy role), instantiated once from
the dev context. The role trusts only this repository's main branch and may
assume the CDK bootstrap roles, which is all `cdk deploy` needs.
"""

import aws_cdk as cdk
from aws_cdk import aws_iam as iam
from constructs import Construct

GITHUB_REPO = "jp-215/Moch-E"


class CicdStack(cdk.Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs: object) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        provider = iam.OpenIdConnectProvider(
            self,
            "GithubOidc",
            url="https://token.actions.githubusercontent.com",
            client_ids=["sts.amazonaws.com"],
        )

        deploy_role = iam.Role(
            self,
            "GithubDeployRole",
            role_name="moche-github-deploy",
            assumed_by=iam.WebIdentityPrincipal(
                provider.open_id_connect_provider_arn,
                conditions={
                    "StringEquals": {
                        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
                    },
                    "StringLike": {
                        "token.actions.githubusercontent.com:sub": (
                            f"repo:{GITHUB_REPO}:ref:refs/heads/main"
                        )
                    },
                },
            ),
            description="GitHub Actions deploys Moch-E via the CDK bootstrap roles.",
            max_session_duration=cdk.Duration.hours(1),
        )
        deploy_role.add_to_policy(
            iam.PolicyStatement(
                sid="AssumeCdkBootstrapRoles",
                actions=["sts:AssumeRole"],
                resources=[f"arn:aws:iam::{self.account}:role/cdk-*"],
            )
        )

        cdk.CfnOutput(self, "DeployRoleArn", value=deploy_role.role_arn)
