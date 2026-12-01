"""Deterministic catalog of supported remediation recommendation strategies.

The catalog contains advisory actions only. It does not execute actions,
authorize changes, or bypass policy validation and human approval.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from .remediation_models import (
    ImpactLevel,
    RecommendationType,
    RemediationCategory,
    RiskLevel,
)


@dataclass(frozen=True, slots=True)
class RemediationStrategy:
    """Immutable definition of one predefined recommendation strategy."""

    strategy_id: str
    category: RemediationCategory
    title: str
    recommendation_type: RecommendationType
    recommended_action: str
    rationale: str
    risk_level: RiskLevel
    impact_level: ImpactLevel
    expected_impact: str


_STRATEGIES: tuple[RemediationStrategy, ...] = (
    RemediationStrategy(
        strategy_id="SERVICE_AVAILABILITY_RECOVERY",
        category="SERVICE_UNAVAILABLE",
        title="Service Availability Recovery",
        recommendation_type="REMEDIATION",
        recommended_action=(
            "Assess service health, recent deployments, and dependency status. "
            "Consider a controlled service restart only after policy validation "
            "and explicit human approval."
        ),
        rationale=(
            "The RCA candidate indicates a possible service availability "
            "failure. A controlled restart may be considered, but its safety "
            "and suitability must be evaluated before any execution."
        ),
        risk_level="MODERATE",
        impact_level="HIGH",
        expected_impact=(
            "If the suspected availability issue is confirmed and the proposed "
            "action is appropriate, service availability may improve. A restart "
            "could temporarily interrupt active requests."
        ),
    ),
    RemediationStrategy(
        strategy_id="CPU_PRESSURE_INVESTIGATION",
        category="HIGH_CPU",
        title="CPU Pressure Investigation",
        recommendation_type="INVESTIGATION",
        recommended_action=(
            "Inspect CPU utilization, workload patterns, resource consumption, "
            "and recent workload changes. Evaluate whether scaling is appropriate."
        ),
        rationale=(
            "Elevated CPU utilization may indicate resource pressure. "
            "Additional investigation is required before selecting a "
            "resource or capacity change."
        ),
        risk_level="LOW",
        impact_level="MODERATE",
        expected_impact=(
            "Investigation may identify workload or resource constraints "
            "contributing to elevated CPU utilization. No performance "
            "improvement is guaranteed by investigation alone."
        ),
    ),
    RemediationStrategy(
        strategy_id="DB_CONNECTION_POOL_INVESTIGATION",
        category="DATABASE_CONNECTION_EXHAUSTION",
        title="Database Connection Pool Investigation",
        recommendation_type="INVESTIGATION",
        recommended_action=(
            "Inspect database connection usage, connection pool limits, "
            "connection acquisition timeouts, and connection release behavior."
        ),
        rationale=(
            "Connection exhaustion may result from pool configuration, "
            "workload demand, or connections not being released. "
            "The underlying cause must be investigated."
        ),
        risk_level="LOW",
        impact_level="MODERATE",
        expected_impact=(
            "Investigation may identify connection pool bottlenecks, "
            "connection leaks, or demand-related constraints. Database "
            "availability is not guaranteed to improve without a validated fix."
        ),
    ),
    RemediationStrategy(
        strategy_id="DEPENDENCY_LATENCY_INVESTIGATION",
        category="HIGH_LATENCY",
        title="Dependency Latency Investigation",
        recommendation_type="INVESTIGATION",
        recommended_action=(
            "Inspect dependency response times, distributed traces, "
            "downstream service health, and recent latency changes."
        ),
        rationale=(
            "Elevated latency may originate in the affected service or "
            "one of its dependencies. Trace and timing evidence should "
            "guide further investigation."
        ),
        risk_level="LOW",
        impact_level="MODERATE",
        expected_impact=(
            "Investigation may help isolate a slow dependency or service "
            "interaction contributing to latency. Response-time improvement "
            "is not guaranteed."
        ),
    ),
    RemediationStrategy(
        strategy_id="MEMORY_PRESSURE_INVESTIGATION",
        category="MEMORY_PRESSURE",
        title="Memory Pressure Investigation",
        recommendation_type="INVESTIGATION",
        recommended_action=(
            "Inspect memory utilization, memory growth patterns, workload "
            "behavior, and configured resource limits. Evaluate whether "
            "resource limit changes are appropriate."
        ),
        rationale=(
            "Memory pressure may be associated with workload demand, "
            "memory growth, or resource configuration. Further evidence "
            "is required before selecting a resource change."
        ),
        risk_level="LOW",
        impact_level="MODERATE",
        expected_impact=(
            "Investigation may identify memory growth, workload pressure, "
            "or resource constraints. Stability improvement is not guaranteed "
            "without a validated corrective action."
        ),
    ),
)


def _build_catalog() -> Mapping[str, RemediationStrategy]:
    """Build and validate the immutable strategy lookup."""

    catalog: dict[str, RemediationStrategy] = {}
    categories: set[str] = set()

    for strategy in _STRATEGIES:
        if strategy.strategy_id in catalog:
            raise ValueError(
                f"Duplicate remediation strategy ID: {strategy.strategy_id}"
            )

        if strategy.category in categories:
            raise ValueError(
                f"Duplicate remediation category: {strategy.category}"
            )

        if not strategy.expected_impact.strip():
            raise ValueError(
                f"Missing expected impact for strategy: {strategy.strategy_id}"
            )

        catalog[strategy.strategy_id] = strategy
        categories.add(strategy.category)

    return MappingProxyType(catalog)


REMEDIATION_STRATEGIES = _build_catalog()


def get_strategy_by_id(
    strategy_id: str,
) -> RemediationStrategy | None:
    """Return a strategy by its exact identifier."""

    return REMEDIATION_STRATEGIES.get(strategy_id)


def get_strategy_for_category(
    category: str,
) -> RemediationStrategy | None:
    """Return the predefined strategy for a supported RCA category."""

    for strategy in REMEDIATION_STRATEGIES.values():
        if strategy.category == category:
            return strategy

    return None


def list_remediation_strategies() -> tuple[RemediationStrategy, ...]:
    """Return all predefined strategies in deterministic catalog order."""

    return tuple(REMEDIATION_STRATEGIES.values())
