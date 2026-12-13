"""Observability stack (§7, Phase 7): CloudWatch alarms + dashboard, and a
CloudTrail trail of management events into an encrypted bucket.
"""

import aws_cdk as cdk
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_cloudtrail as cloudtrail
from aws_cdk import aws_cloudwatch as cw
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_sqs as sqs
from constructs import Construct

from stacks.config import EnvConfig


class ObservabilityStack(cdk.Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        cfg: EnvConfig,
        api: apigw.RestApi,
        functions: list[lambda_.IFunction],
        dlq: sqs.IQueue,
        **kwargs: object,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        alarms: list[cw.Alarm] = []

        api_5xx = cw.Metric(
            namespace="AWS/ApiGateway",
            metric_name="5XXError",
            dimensions_map={"ApiName": api.rest_api_name, "Stage": cfg.name},
            statistic="Sum",
            period=cdk.Duration.minutes(5),
        )
        alarms.append(
            cw.Alarm(
                self,
                "Api5xx",
                alarm_name=f"moche-{cfg.name}-api-5xx",
                metric=api_5xx,
                threshold=1,
                evaluation_periods=1,
                treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            )
        )
        api_p95 = cw.Metric(
            namespace="AWS/ApiGateway",
            metric_name="Latency",
            dimensions_map={"ApiName": api.rest_api_name, "Stage": cfg.name},
            statistic="p95",
            period=cdk.Duration.minutes(5),
        )
        alarms.append(
            cw.Alarm(
                self,
                "ApiP95",
                alarm_name=f"moche-{cfg.name}-api-p95",
                metric=api_p95,
                threshold=3000,
                evaluation_periods=3,
                treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            )
        )

        for fn in functions:
            short = fn.node.id.removesuffix("Fn")
            alarms.append(
                cw.Alarm(
                    self,
                    f"{short}Errors",
                    alarm_name=f"moche-{cfg.name}-{short}-errors",
                    metric=fn.metric_errors(period=cdk.Duration.minutes(5)),
                    threshold=1,
                    evaluation_periods=1,
                    treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
                )
            )
            alarms.append(
                cw.Alarm(
                    self,
                    f"{short}Throttles",
                    alarm_name=f"moche-{cfg.name}-{short}-throttles",
                    metric=fn.metric_throttles(period=cdk.Duration.minutes(5)),
                    threshold=1,
                    evaluation_periods=1,
                    treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
                )
            )

        alarms.append(
            cw.Alarm(
                self,
                "DlqDepth",
                alarm_name=f"moche-{cfg.name}-ingest-dlq-depth",
                metric=dlq.metric_approximate_number_of_messages_visible(
                    period=cdk.Duration.minutes(5)
                ),
                threshold=1,
                evaluation_periods=1,
                treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            )
        )
        alarms.append(
            cw.Alarm(
                self,
                "InvalidWebhookSignatures",
                alarm_name=f"moche-{cfg.name}-invalid-webhook-signatures",
                metric=cw.Metric(
                    namespace="MochE",
                    metric_name="InvalidWebhookSignature",
                    dimensions_map={"service": "event-processor"},
                    statistic="Sum",
                    period=cdk.Duration.minutes(5),
                ),
                threshold=1,
                evaluation_periods=1,
                treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            )
        )

        dashboard = cw.Dashboard(self, "Dashboard", dashboard_name=f"moche-{cfg.name}")
        dashboard.add_widgets(
            cw.GraphWidget(title="API 5xx", left=[api_5xx], width=8),
            cw.GraphWidget(title="API p95 latency (ms)", left=[api_p95], width=8),
            cw.GraphWidget(
                title="Lambda errors",
                left=[fn.metric_errors(period=cdk.Duration.minutes(5)) for fn in functions],
                width=8,
            ),
        )
        dashboard.add_widgets(
            cw.GraphWidget(
                title="DLQ depth",
                left=[
                    dlq.metric_approximate_number_of_messages_visible(
                        period=cdk.Duration.minutes(5)
                    )
                ],
                width=8,
            ),
            cw.GraphWidget(
                title="Invalid webhook signatures",
                left=[
                    cw.Metric(
                        namespace="MochE",
                        metric_name="InvalidWebhookSignature",
                        dimensions_map={"service": "event-processor"},
                        statistic="Sum",
                        period=cdk.Duration.minutes(5),
                    )
                ],
                width=8,
            ),
        )

        # CloudTrail: management events into an encrypted bucket (§7 audit row).
        trail_bucket = s3.Bucket(
            self,
            "TrailBucket",
            bucket_name=f"moche-{cfg.name}-cloudtrail-{self.account}",
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=cdk.RemovalPolicy.RETAIN,
        )
        cloudtrail.Trail(
            self,
            "Trail",
            trail_name=f"moche-{cfg.name}",
            bucket=trail_bucket,
            is_multi_region_trail=False,
            include_global_service_events=True,
            management_events=cloudtrail.ReadWriteType.ALL,
        )

        self.alarms = alarms
        cdk.CfnOutput(self, "DashboardName", value=f"moche-{cfg.name}")
