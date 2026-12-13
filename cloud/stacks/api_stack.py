"""API stack (§7): API Gateway (REST) with the Cognito authorizer, the
pm-api / dev-api / event-processor Lambdas (arm64 container images), the
GitHub ingest path (/ingest/github → SQS + DLQ → event processor), the daily
EventBridge Scheduler digest, and the GitHub webhook secret.
"""

import json
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_ecr_assets as ecr_assets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_kms as kms
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_lambda_event_sources as event_sources
from aws_cdk import aws_logs as logs
from aws_cdk import aws_scheduler as scheduler
from aws_cdk import aws_secretsmanager as secretsmanager
from aws_cdk import aws_sqs as sqs
from aws_cdk import aws_wafv2 as wafv2
from constructs import Construct

from stacks.config import EnvConfig

REPO_ROOT = Path(__file__).resolve().parents[2]

# Keep the Docker build context (and the CDK asset hash) free of local noise.
ASSET_EXCLUDES = [
    ".git",
    ".venv",
    "node_modules",
    "cdk.out",
    "frontend",
    "docs",
    "scripts",
    "cloud",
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

        # Frontend hosting (ADR-0005): the owner's repo-connected Amplify
        # Hosting app serves the SPA; its origin feeds CORS below.
        web_origin = cfg.web_origin

        def make_fn(
            name: str, dockerfile: str, env: dict[str, str], timeout_seconds: int = 15
        ) -> lambda_.DockerImageFunction:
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
                timeout=cdk.Duration.seconds(timeout_seconds),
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
            "backend/lambdas/pm_api/Dockerfile",
            {
                "POWERTOOLS_SERVICE_NAME": "pm-api",
                **{f"{k.upper()}_TABLE": t.table_name for k, t in tables.items()},
                "USER_POOL_ID": user_pool.user_pool_id,
                "CORS_EXTRA_ORIGINS": web_origin,
            },
        )
        for name in ("projects", "requirements", "devtasks", "sources", "statusreports"):
            tables[name].grant_read_write_data(self.pm_fn)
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
            "backend/lambdas/dev_api/Dockerfile",
            {
                "POWERTOOLS_SERVICE_NAME": "dev-api",
                **{f"{k.upper()}_TABLE": t.table_name for k, t in tables.items()},
                "CORS_EXTRA_ORIGINS": web_origin,
            },
        )
        tables["projects"].grant_read_data(self.dev_fn)
        tables["devtasks"].grant_read_write_data(self.dev_fn)
        tables["requirements"].grant_read_write_data(self.dev_fn)  # IN_DEVELOPMENT sync
        dev_role = self.dev_fn.role
        assert dev_role is not None
        dev_role.add_managed_policy(activities_append_only_policy)
        data_key.grant_encrypt_decrypt(self.dev_fn)

        # ----------------------------------------------- ingest + processor
        # Separate CMK for the integration layer (SQS + secret): the data
        # key lives in the data stack and granting it to this stack's
        # Secrets Manager reads would create a cross-stack cycle.
        integration_key = kms.Key(
            self,
            "IntegrationKey",
            alias=f"moche-{cfg.name}-integration",
            description=f"Moch-E {cfg.name} CMK for SQS and Secrets Manager",
            enable_key_rotation=True,
            removal_policy=cdk.RemovalPolicy.RETAIN,
        )
        self.dlq = sqs.Queue(
            self,
            "IngestDlq",
            queue_name=f"moche-{cfg.name}-ingest-dlq",
            encryption=sqs.QueueEncryption.KMS,
            encryption_master_key=integration_key,
            retention_period=cdk.Duration.days(14),
        )
        self.queue = sqs.Queue(
            self,
            "IngestQueue",
            queue_name=f"moche-{cfg.name}-ingest",
            encryption=sqs.QueueEncryption.KMS,
            encryption_master_key=integration_key,
            visibility_timeout=cdk.Duration.seconds(120),
            dead_letter_queue=sqs.DeadLetterQueue(max_receive_count=5, queue=self.dlq),
        )

        self.github_secret = secretsmanager.Secret(
            self,
            "GithubSecret",
            secret_name=f"moche-{cfg.name}-github",
            description="GitHub webhook secret and token for Moch-E (§5.6).",
            encryption_key=integration_key,
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template=json.dumps({"token": ""}),
                generate_string_key="webhookSecret",
                exclude_punctuation=True,
                password_length=40,
            ),
        )

        self.event_fn = make_fn(
            "event-processor",
            "backend/lambdas/event_processor/Dockerfile",
            {
                "POWERTOOLS_SERVICE_NAME": "event-processor",
                **{f"{k.upper()}_TABLE": t.table_name for k, t in tables.items()},
                "GITHUB_SECRET_ARN": self.github_secret.secret_arn,
            },
            timeout_seconds=60,
        )
        for name in ("projects", "requirements", "devtasks", "statusreports"):
            tables[name].grant_read_write_data(self.event_fn)
        event_role = self.event_fn.role
        assert event_role is not None
        event_role.add_managed_policy(activities_append_only_policy)
        data_key.grant_encrypt_decrypt(self.event_fn)
        self.github_secret.grant_read(self.event_fn)
        self.event_fn.add_event_source(event_sources.SqsEventSource(self.queue, batch_size=10))

        # Daily digest at 08:30 (default project timezone; per-project
        # schedules are an open item — §7 integration row).
        scheduler_role = iam.Role(
            self,
            "DigestSchedulerRole",
            assumed_by=iam.ServicePrincipal("scheduler.amazonaws.com"),
        )
        self.queue.grant_send_messages(scheduler_role)
        scheduler.CfnSchedule(
            self,
            "DailyDigest",
            name=f"moche-{cfg.name}-daily-digest",
            flexible_time_window=scheduler.CfnSchedule.FlexibleTimeWindowProperty(mode="OFF"),
            schedule_expression="cron(30 8 * * ? *)",
            schedule_expression_timezone="America/Los_Angeles",
            target=scheduler.CfnSchedule.TargetProperty(
                arn=self.queue.queue_arn,
                role_arn=scheduler_role.role_arn,
                input=json.dumps({"kind": "daily_digest"}),
            ),
        )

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
                allow_origins=["http://localhost:5173", web_origin],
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

        # /ingest/github: no Cognito; raw body + signature headers to SQS.
        ingest_role = iam.Role(
            self,
            "IngestApiRole",
            assumed_by=iam.ServicePrincipal("apigateway.amazonaws.com"),
        )
        self.queue.grant_send_messages(ingest_role)
        send_template = (
            "Action=SendMessage"
            "&MessageBody=$util.urlEncode($input.body)"
            "&MessageAttribute.1.Name=signature"
            "&MessageAttribute.1.Value.StringValue="
            "$util.urlEncode($input.params('X-Hub-Signature-256'))"
            "&MessageAttribute.1.Value.DataType=String"
            "&MessageAttribute.2.Name=event"
            "&MessageAttribute.2.Value.StringValue="
            "$util.urlEncode($input.params('X-GitHub-Event'))"
            "&MessageAttribute.2.Value.DataType=String"
        )
        ingest = self.api.root.add_resource("ingest").add_resource("github")
        ingest.add_method(
            "POST",
            apigw.AwsIntegration(
                service="sqs",
                path=f"{cdk.Aws.ACCOUNT_ID}/{self.queue.queue_name}",
                integration_http_method="POST",
                options=apigw.IntegrationOptions(
                    credentials_role=ingest_role,
                    request_parameters={
                        "integration.request.header.Content-Type": (
                            "'application/x-www-form-urlencoded'"
                        )
                    },
                    request_templates={
                        "application/json": send_template,
                        "application/x-www-form-urlencoded": send_template,
                    },
                    integration_responses=[
                        apigw.IntegrationResponse(
                            status_code="200",
                            response_templates={"application/json": '{"ok": true}'},
                        )
                    ],
                ),
            ),
            authorization_type=apigw.AuthorizationType.NONE,
            method_responses=[apigw.MethodResponse(status_code="200")],
        )

        # Rate limiter on the API itself (owner request): a REGIONAL WAF
        # rate-based rule bound to the stage, so the limit holds even for
        # callers that bypass CloudFront and hit execute-api directly.
        api_waf = wafv2.CfnWebACL(
            self,
            "ApiRateLimiter",
            name=f"moche-{cfg.name}-api-rate-limit",
            scope="REGIONAL",
            default_action=wafv2.CfnWebACL.DefaultActionProperty(allow={}),
            visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                cloud_watch_metrics_enabled=True,
                metric_name=f"moche-{cfg.name}-api-rate-limit",
                sampled_requests_enabled=True,
            ),
            rules=[
                wafv2.CfnWebACL.RuleProperty(
                    name="PerIpRateLimit",
                    priority=1,
                    action=wafv2.CfnWebACL.RuleActionProperty(block={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        rate_based_statement=wafv2.CfnWebACL.RateBasedStatementProperty(
                            aggregate_key_type="IP",
                            limit=1000,  # per 5 minutes
                        )
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name="PerIpRateLimit",
                        sampled_requests_enabled=True,
                    ),
                )
            ],
        )
        wafv2.CfnWebACLAssociation(
            self,
            "ApiRateLimiterAssociation",
            resource_arn=(
                f"arn:aws:apigateway:{self.region}::/restapis/"
                f"{self.api.rest_api_id}/stages/{cfg.name}"
            ),
            web_acl_arn=api_waf.attr_arn,
        )

        cdk.CfnOutput(self, "ApiUrl", value=self.api.url)
        cdk.CfnOutput(self, "WebUrl", value=web_origin)
        cdk.CfnOutput(self, "IngestUrl", value=f"{self.api.url}ingest/github")
        cdk.CfnOutput(self, "GithubSecretArn", value=self.github_secret.secret_arn)
