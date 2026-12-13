"""Per-environment configuration (§5.6, §7).

- Deletion protection is on in staging and prod only.
- TOTP MFA is required in prod (staging mirrors prod to stay prod-like), optional in dev.
- Log retention: 30 days in dev, 365 in staging/prod.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class EnvConfig:
    name: str
    region: str
    deletion_protection: bool
    mfa_required: bool
    log_retention_days: int
    # The Amplify Hosting origin allowed by CORS (ADR-0005).
    web_origin: str = "https://main.d1s8mwrg6xwasw.amplifyapp.com"


_ENVS: dict[str, EnvConfig] = {
    "dev": EnvConfig(
        name="dev",
        region="us-east-1",
        deletion_protection=False,
        mfa_required=False,
        log_retention_days=30,
    ),
    "staging": EnvConfig(
        name="staging",
        region="us-east-1",
        deletion_protection=True,
        mfa_required=True,
        log_retention_days=365,
    ),
    "prod": EnvConfig(
        name="prod",
        region="us-east-1",
        deletion_protection=True,
        mfa_required=True,
        log_retention_days=365,
    ),
}


def get_env_config(name: str) -> EnvConfig:
    if name not in _ENVS:
        raise ValueError(f"Unknown environment {name!r}; expected one of {sorted(_ENVS)}")
    return _ENVS[name]
