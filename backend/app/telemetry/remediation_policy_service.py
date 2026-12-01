"""Service entry point for incident-level remediation policy validation."""

from .remediation_models import RemediationPlan
from .remediation_policy_config import (
    DEFAULT_REMEDIATION_POLICY,
    RemediationPolicyConfig,
)
from .remediation_policy_evaluator import validate_remediation_plan
from .remediation_policy_models import RemediationPolicyValidation


def validate_plan_policy(
    plan: RemediationPlan,
    config: RemediationPolicyConfig = DEFAULT_REMEDIATION_POLICY,
) -> RemediationPolicyValidation:
    """Validate a complete advisory plan against the active policy."""

    return validate_remediation_plan(plan=plan, config=config)
