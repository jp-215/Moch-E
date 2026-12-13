"""Identity stack: Cognito user pool, the three role groups, and the SPA app
client (§5.6, §7).

- Invite-only: self sign-up disabled; PMs invite members (admin-create).
- TOTP MFA: optional in dev, required in staging/prod.
- Tokens: access/id 60 minutes, refresh 30 days.
- The agentic-mesh app client (client-credentials + custom scopes) is planned
  in ADR-0003 and intentionally not created yet.
"""

import aws_cdk as cdk
from aws_cdk import aws_cognito as cognito
from constructs import Construct

from stacks.config import EnvConfig

GROUPS: dict[str, str] = {
    "PM": "Project managers",
    "DEVELOPER": "Development team",
    "BUSINESS": "Business stakeholders",
}


class IdentityStack(cdk.Stack):
    def __init__(
        self, scope: Construct, construct_id: str, *, cfg: EnvConfig, **kwargs: object
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        self.user_pool = cognito.UserPool(
            self,
            "UserPool",
            user_pool_name=f"moche-{cfg.name}",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            standard_attributes=cognito.StandardAttributes(
                email=cognito.StandardAttribute(required=True, mutable=True),
            ),
            password_policy=cognito.PasswordPolicy(
                min_length=12,
                require_lowercase=True,
                require_uppercase=True,
                require_digits=True,
                require_symbols=True,
                temp_password_validity=cdk.Duration.days(7),
            ),
            mfa=cognito.Mfa.REQUIRED if cfg.mfa_required else cognito.Mfa.OPTIONAL,
            mfa_second_factor=cognito.MfaSecondFactor(sms=False, otp=True),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            removal_policy=(
                cdk.RemovalPolicy.RETAIN if cfg.deletion_protection else cdk.RemovalPolicy.DESTROY
            ),
        )

        for group_name, description in GROUPS.items():
            cognito.CfnUserPoolGroup(
                self,
                f"Group{group_name.capitalize()}",
                user_pool_id=self.user_pool.user_pool_id,
                group_name=group_name,
                description=description,
            )

        # SPA client: no secret, SRP + refresh only (§7).
        self.spa_client = self.user_pool.add_client(
            "SpaClient",
            user_pool_client_name=f"moche-{cfg.name}-spa",
            generate_secret=False,
            auth_flows=cognito.AuthFlow(user_srp=True),
            access_token_validity=cdk.Duration.minutes(60),
            id_token_validity=cdk.Duration.minutes(60),
            refresh_token_validity=cdk.Duration.days(30),
            prevent_user_existence_errors=True,
        )

        cdk.CfnOutput(self, "UserPoolId", value=self.user_pool.user_pool_id)
        cdk.CfnOutput(self, "SpaClientId", value=self.spa_client.user_pool_client_id)
