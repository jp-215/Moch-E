"""Edge stack (§7, Phase 7): AWS WAF + CloudFront in front of API Gateway.

No custom domain yet (none registered) — the CloudFront domain fronts the
API; Route 53 + ACM attach when a domain exists (ADR-0004).
"""

import aws_cdk as cdk
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_wafv2 as wafv2
from constructs import Construct

from stacks.config import EnvConfig


def _managed_rule(name: str, priority: int) -> wafv2.CfnWebACL.RuleProperty:
    return wafv2.CfnWebACL.RuleProperty(
        name=name,
        priority=priority,
        override_action=wafv2.CfnWebACL.OverrideActionProperty(none={}),
        statement=wafv2.CfnWebACL.StatementProperty(
            managed_rule_group_statement=wafv2.CfnWebACL.ManagedRuleGroupStatementProperty(
                vendor_name="AWS", name=name
            )
        ),
        visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
            cloud_watch_metrics_enabled=True,
            metric_name=name,
            sampled_requests_enabled=True,
        ),
    )


class EdgeStack(cdk.Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        cfg: EnvConfig,
        api: apigw.RestApi,
        **kwargs: object,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        # §5.6: managed core rules, known bad inputs, IP reputation + rate limit.
        web_acl = wafv2.CfnWebACL(
            self,
            "WebAcl",
            name=f"moche-{cfg.name}-api",
            scope="CLOUDFRONT",
            default_action=wafv2.CfnWebACL.DefaultActionProperty(allow={}),
            visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                cloud_watch_metrics_enabled=True,
                metric_name=f"moche-{cfg.name}-api",
                sampled_requests_enabled=True,
            ),
            rules=[
                _managed_rule("AWSManagedRulesCommonRuleSet", 10),
                _managed_rule("AWSManagedRulesKnownBadInputsRuleSet", 20),
                _managed_rule("AWSManagedRulesAmazonIpReputationList", 30),
                wafv2.CfnWebACL.RuleProperty(
                    name="RateLimit",
                    priority=40,
                    action=wafv2.CfnWebACL.RuleActionProperty(block={}),
                    statement=wafv2.CfnWebACL.StatementProperty(
                        rate_based_statement=wafv2.CfnWebACL.RateBasedStatementProperty(
                            aggregate_key_type="IP", limit=2000
                        )
                    ),
                    visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                        cloud_watch_metrics_enabled=True,
                        metric_name="RateLimit",
                        sampled_requests_enabled=True,
                    ),
                ),
            ],
        )

        origin = origins.HttpOrigin(
            f"{api.rest_api_id}.execute-api.{self.region}.amazonaws.com",
            origin_path=f"/{cfg.name}",
        )
        self.distribution = cloudfront.Distribution(
            self,
            "ApiDistribution",
            comment=f"moche-{cfg.name} api edge",
            default_behavior=cloudfront.BehaviorOptions(
                origin=origin,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                # Caching off for the API; forward Authorization + query strings.
                cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
            ),
            web_acl_id=web_acl.attr_arn,
        )
        cdk.CfnOutput(self, "EdgeDomain", value=self.distribution.distribution_domain_name)
