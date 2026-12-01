"""Default fail-closed policy configuration for remediation validation."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RemediationPolicyConfig:
    policy_version: str = "1.0.0"

    # Only explicitly listed strategies may enter the approval workflow.
    allowed_strategy_ids: frozenset[str] = frozenset({
        "SERVICE_AVAILABILITY_RECOVERY",
        "CPU_PRESSURE_INVESTIGATION",
        "DB_CONNECTION_POOL_INVESTIGATION",
        "DEPENDENCY_LATENCY_INVESTIGATION",
        "MEMORY_PRESSURE_INVESTIGATION",
    })

    allowed_risk_levels: frozenset[str] = frozenset({
        "LOW",
        "MODERATE",
    })

    blocked_service_names: frozenset[str] = frozenset()

    require_verified_rca: bool = True
    require_high_confidence: bool = True
    require_available_evidence: bool = True
    require_exact_catalog_action: bool = True
    require_exact_catalog_rationale: bool = True


DEFAULT_REMEDIATION_POLICY = RemediationPolicyConfig()
