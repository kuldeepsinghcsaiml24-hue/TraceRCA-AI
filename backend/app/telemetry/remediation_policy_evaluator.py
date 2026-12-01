"""Fail-closed policy evaluation for advisory remediation recommendations."""

from .remediation_catalog import get_strategy_by_id
from .remediation_models import RemediationRecommendation, RemediationPlan
from .remediation_policy_config import (
    DEFAULT_REMEDIATION_POLICY,
    RemediationPolicyConfig,
)
from .remediation_policy_models import (
    PolicyViolation,
    RecommendationPolicyResult,
    RemediationPolicyValidation,
)


def _rule(rule_id: str, message: str) -> PolicyViolation:
    return PolicyViolation(
        rule_id=rule_id,
        message=message,
        severity="ERROR",
    )


def evaluate_recommendation_policy(
    recommendation: RemediationRecommendation,
    evidence_status: str,
    config: RemediationPolicyConfig = DEFAULT_REMEDIATION_POLICY,
) -> RecommendationPolicyResult:
    """Evaluate one recommendation without authorizing or executing it."""

    violations: list[PolicyViolation] = []
    warnings: list[PolicyViolation] = []

    def block(rule_id: str, message: str) -> None:
        violations.append(_rule(rule_id, message))

    if recommendation.execution_status != "NOT_EXECUTED":
        block("EXECUTION_STATE", "Recommendation execution state is not NOT_EXECUTED.")

    if recommendation.service_name.casefold() in {
        name.casefold() for name in config.blocked_service_names
    }:
        block("SERVICE_RESTRICTED", "The target service is restricted by policy.")

    strategy = None

    if recommendation.strategy_id is None:
        if recommendation.classification_status == "SUPPORTED":
            block("STRATEGY_REQUIRED", "Supported recommendations must reference a strategy.")
        elif recommendation.recommendation_type != "INVESTIGATION":
            block("UNSUPPORTED_ACTION", "Recommendations without a strategy must remain investigation-only.")
    else:
        if recommendation.strategy_id not in config.allowed_strategy_ids:
            block("STRATEGY_NOT_ALLOWLISTED", "The strategy is not permitted by the active policy.")
        strategy = get_strategy_by_id(recommendation.strategy_id)

        if strategy is None:
            block("UNKNOWN_STRATEGY", "The strategy does not exist in the approved catalog.")
        else:
            if strategy.category != recommendation.category:
                block("CATEGORY_MISMATCH", "The recommendation category does not match its catalog strategy.")

            # A catalog remediation strategy may be safely downgraded
            # to investigation while RCA verification/confidence is insufficient.
            # The reverse escalation is never permitted.
            safe_investigation_downgrade = (
                strategy.recommendation_type == "REMEDIATION"
                and recommendation.recommendation_type == "INVESTIGATION"
            )

            if (
                strategy.recommendation_type != recommendation.recommendation_type
                and not safe_investigation_downgrade
            ):
                block("RECOMMENDATION_TYPE_MISMATCH", "The recommendation type does not match its catalog strategy.")

            # Investigation wording is deliberately non-executable and need
            # not equal the catalog's executable remediation action.
            # Exact catalog matching remains mandatory for remediation and
            # for strategies whose catalog type is INVESTIGATION.
            if not safe_investigation_downgrade:
                if config.require_exact_catalog_action and (
                    recommendation.recommended_action != strategy.recommended_action
                ):
                    block("ACTION_TAMPERING", "The recommended action differs from the approved catalog action.")

                if config.require_exact_catalog_rationale and (
                    recommendation.rationale != strategy.rationale
                ):
                    block("RATIONALE_MISMATCH", "The recommended rationale differs from the approved catalog rationale.")

            if recommendation.risk_level != strategy.risk_level:
                block("RISK_METADATA_MISMATCH", "The recommendation risk does not match catalog risk metadata.")

            if recommendation.impact_level != strategy.impact_level:
                block("IMPACT_METADATA_MISMATCH", "The recommendation impact does not match catalog metadata.")

            if recommendation.expected_impact != strategy.expected_impact:
                block("EXPECTED_IMPACT_MISMATCH", "The expected impact differs from catalog metadata.")

            if strategy.risk_level not in config.allowed_risk_levels:
                block("RISK_NOT_ALLOWED", "The strategy risk level is not permitted by policy.")

    is_remediation = recommendation.recommendation_type == "REMEDIATION"

    if is_remediation:
        if recommendation.classification_status != "SUPPORTED":
            block("CLASSIFICATION_REQUIRED", "Remediation requires SUPPORTED classification.")

        if config.require_verified_rca and recommendation.source_verification_status != "VERIFIED":
            block("RCA_NOT_VERIFIED", "Remediation requires a VERIFIED RCA candidate.")

        confidence = recommendation.source_confidence_assessment
        if config.require_high_confidence:
            if confidence is None:
                block("CONFIDENCE_MISSING", "Remediation requires an evidence confidence assessment.")
            elif confidence.confidence_level != "HIGH":
                block("CONFIDENCE_INSUFFICIENT", "Remediation requires HIGH evidence confidence.")

        if config.require_available_evidence and evidence_status != "AVAILABLE":
            block("EVIDENCE_UNAVAILABLE", "Remediation requires AVAILABLE investigation evidence.")

        if recommendation.risk_level == "HIGH":
            block("HIGH_RISK_BLOCKED", "HIGH-risk remediation is blocked by default.")

    else:
        warnings.append(
            PolicyViolation(
                rule_id="INVESTIGATION_ONLY",
                message="This recommendation is retained for investigation and cannot enter remediation execution.",
                severity="INFO",
            )
        )

    decision = (
        "BLOCKED"
        if violations
        else "ELIGIBLE_FOR_APPROVAL"
        if is_remediation
        else "INVESTIGATION_ONLY"
    )

    return RecommendationPolicyResult(
        recommendation_id=recommendation.recommendation_id,
        candidate_id=recommendation.candidate_id,
        decision=decision,
        violations=violations,
        warnings=warnings,
        policy_version=config.policy_version,
        human_approval_required=True,
        execution_authorized=False,
        execution_status="NOT_EXECUTED",
    )


def validate_remediation_plan(
    plan: RemediationPlan,
    config: RemediationPolicyConfig = DEFAULT_REMEDIATION_POLICY,
) -> RemediationPolicyValidation:
    """Validate every recommendation and derive the incident-level result."""

    results = [
        evaluate_recommendation_policy(
            recommendation=item,
            evidence_status=plan.evidence_status,
            config=config,
        )
        for item in plan.recommendations
    ]

    decisions = {item.decision for item in results}

    if not results:
        status = "NO_RECOMMENDATIONS"
    elif decisions == {"BLOCKED"}:
        status = "BLOCKED"
    elif "BLOCKED" in decisions:
        status = "PARTIALLY_BLOCKED"
    else:
        status = "VALIDATED"

    limitations = list(plan.limitations)

    if any(item.decision == "INVESTIGATION_ONLY" for item in results):
        limitations.append(
            "Investigation-only recommendations are not eligible for remediation execution."
        )

    if any(item.decision == "BLOCKED" for item in results):
        limitations.append(
            "Blocked recommendations must not proceed to the human approval workflow."
        )

    if status == "NO_RECOMMENDATIONS":
        limitations.append("No recommendations were available for policy validation.")

    return RemediationPolicyValidation(
        incident_id=plan.incident_id,
        validation_status=status,
        recommendation_results=results,
        policy_version=config.policy_version,
        limitations=list(dict.fromkeys(limitations)),
        human_approval_required=True,
        execution_authorized=False,
        execution_status="NOT_EXECUTED",
    )
