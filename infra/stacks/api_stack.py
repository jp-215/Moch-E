"""API stack: API Gateway (REST) with the Cognito user pool authorizer, and
the pm-api / dev-api Lambdas as arm64 container images (§7).

Routes (§3): /me, /projects/*, /pm/*, /business/* → pm-api; /dev/* → dev-api.
The /ingest/github integration and the event processor arrive in Phase 4.
"""

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_ecr_assets as ecr_assets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_kms as kms
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct

from stacks.config import EnvConfig

REPO_ROOT = Path(__file__).resolve().parents[2]

# Keep the Docker build context (and the CDK asset hash) free of local noise.
ASSET_EXCLUDES = [
    ".git",
    ".venv",
    "node_modules",
    "cdk.out",
    "web",
    "packages",
    "docs",
    "scripts",
    "infra",
    "**/__pycache__",
    "**/.pytest_cache",
    "**/.mypy_cache",
    "**/.ruff_cache",
]


class ApiStack(cdk.Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        cfg: EnvConfig,
        user_pool: cognito.IUserPool,
        tables: dict[str, dynamodb.ITable],
        data_key: kms.IKey,
        activities_append_only_policy: iam.IManagedPolicy,
        **kwargs: object,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        retention = (
            logs.RetentionDays.ONE_MONTH
            if cfg.log_retention_days <= 30
            else logs.RetentionDays.ONE_YEAR
        )

        def make_fn(name: str, dockerfile: str, env: dict[str, str]) -> lambda_.DockerImageFunction:
            log_group = logs.LogGroup(
                self,
                f"{name}Logs",
                log_group_name=f"/moche/{cfg.name}/{name}",
                retention=retention,
                removal_policy=cdk.RemovalPolicy.DESTROY,
            )
            return lambda_.DockerImageFunction(
                self,
                f"{name}Fn",
                function_name=f"moche-{cfg.name}-{name}",
                code=lambda_.DockerImageCode.from_image_asset(
                    directory=str(REPO_ROOT),
                    file=dockerfile,
                    platform=ecr_assets.Platform.LINUX_ARM64,
                    exclude=ASSET_EXCLUDES,
                ),
                architecture=lambda_.Architecture.ARM_64,
                memory_size=512,
                timeout=cdk.Duration.seconds(15),
                tracing=lambda_.Tracing.ACTIVE,
                log_group=log_group,
                environment={
                    "ENV_NAME": cfg.name,
                    "POWERTOOLS_METRICS_NAMESPACE": "MochE",
                    **env,
                },
            )

        self.pm_fn = make_fn(
            "pm-api",
            "services/pm_api/Dockerfile",
            {
                "POWERTOOLS_SERVICE_NAME": "pm-api",
                "PROJECTS_TABLE": tables["projects"].table_name,
                "ACTIVITIES_TABLE": tables["activities"].table_name,
                "USER_POOL_ID": user_pool.user_pool_id,
            },
        )
        tables["projects"].grant_read_write_data(self.pm_fn)
        # Activities: append-only via the managed policy (Deny update/delete).
        role = self.pm_fn.role
        assert role is not None
        role.add_managed_policy(activities_append_only_policy)
        data_key.grant_encrypt_decrypt(self.pm_fn)
        self.pm_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:AdminGetUser",
                    "cognito-idp:AdminCreateUser",
                    "cognito-idp:AdminAddUserToGroup",
                ],
                resources=[user_pool.user_pool_arn],
            )
        )

        self.dev_fn = make_fn(
            "dev-api",
            "services/dev_api/Dockerfile",
            {"POWERTOOLS_SERVICE_NAME": "dev-api"},
        )
        # Phase 3 grants devtasks access; Phase 1 has no data access.

        authorizer = apigw.CognitoUserPoolsAuthorizer(
            self, "Authorizer", cognito_user_pools=[user_pool]
        )
        access_logs = logs.LogGroup(
            self,
            "ApiAccessLogs",
            log_group_name=f"/moche/{cfg.name}/api-access",
            retention=retention,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )
        self.api = apigw.RestApi(
            self,
            "RestApi",
            rest_api_name=f"moche-{cfg.name}-api",
            cloud_watch_role=True,
            deploy_options=apigw.StageOptions(
                stage_name=cfg.name,
                tracing_enabled=True,
                metrics_enabled=True,
                logging_level=apigw.MethodLoggingLevel.INFO,
                access_log_destination=apigw.LogGroupLogDestination(access_logs),
                access_log_format=apigw.AccessLogFormat.json_with_standard_fields(
                    caller=True,
                    http_method=True,
                    ip=True,
                    protocol=True,
                    request_time=True,
                    resource_path=True,
                    response_length=True,
                    status=True,
                    user=True,
                ),
                throttling_rate_limit=50,
                throttling_burst_limit=100,
            ),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=["http://localhost:5173"],
                allow_headers=["Authorization", "Content-Type"],
                allow_methods=apigw.Cors.ALL_METHODS,
            ),
            default_method_options=apigw.MethodOptions(
                authorizer=authorizer,
                authorization_type=apigw.AuthorizationType.COGNITO,
            ),
        )

        pm_integration = apigw.LambdaIntegration(self.pm_fn)
        dev_integration = apigw.LambdaIntegration(self.dev_fn)

        self.api.root.add_resource("me").add_method("GET", pm_integration)
        for prefix in ("projects", "pm", "business"):
            resource = self.api.root.add_resource(prefix)
            resource.add_proxy(default_integration=pm_integration, any_method=True)
        dev_resource = self.api.root.add_resource("dev")
        dev_resource.add_proxy(default_integration=dev_integration, any_method=True)

        cdk.CfnOutput(self, "ApiUrl", value=self.api.url)
