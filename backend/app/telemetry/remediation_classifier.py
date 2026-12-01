"""Deterministic classification of RCA candidates.

Classification maps hypothesis text to predefined remediation categories.
It does not verify root causes or authorize remediation.
"""

import re
from dataclasses import dataclass

from .rca_models import RCACandidate
from .incident import IncidentEvidence
from .remediation_catalog import get_strategy_for_category
from .remediation_models import (
    ClassificationStatus,
    RemediationCategory,
)


@dataclass(frozen=True, slots=True)
class CandidateClassification:
    """Immutable classification result for one RCA candidate."""

    candidate_id: str
    service_name: str
    category: RemediationCategory
    classification_status: ClassificationStatus
    strategy_id: str | None
    matched_signals: tuple[str, ...]
    limitations: tuple[str, ...]


_CATEGORY_SIGNALS: dict[str, tuple[str, ...]] = {
    "SERVICE_UNAVAILABLE": (
        "service unavailable",
        "service is unavailable",
        "service down",
        "service is down",
        "service outage",
        "service failure",
        "service health check failed",
        "service not responding",
        "payment processor unavailable",
    ),
    "HIGH_CPU": (
        "high cpu",
        "cpu pressure",
        "cpu saturation",
        "cpu utilization high",
        "high cpu utilization",
        "cpu usage high",
        "high cpu usage",
        "cpu overloaded",
    ),
    "DATABASE_CONNECTION_EXHAUSTION": (
        "database connection exhaustion",
        "database connections exhausted",
        "database connection pool exhausted",
        "connection pool exhausted",
        "connection pool exhaustion",
        "too many database connections",
        "too many connections",
        "db connection exhaustion",
        "db connection pool exhausted",
        "database connection limit reached",
    ),
    "HIGH_LATENCY": (
        "high latency",
        "increased latency",
        "elevated latency",
        "latency spike",
        "slow response",
        "slow responses",
        "response time increased",
        "high response time",
        "p95 latency",
        "p99 latency",
    ),
    "MEMORY_PRESSURE": (
        "memory pressure",
        "high memory",
        "high memory usage",
        "memory usage high",
        "memory utilization high",
        "memory exhaustion",
        "out of memory",
        "memory limit exceeded",
        "oom",
    ),
}


_NEGATION_PREFIX = re.compile(
    r"\b(?:"
    r"not(?!\s+only)|never|no|without|neither|nor|"
    r"ruled\s+out|rules\s+out|excluded"
    r")\b(?:\s+\w+){0,4}\s*$"
)

_NEGATION_SUFFIX = re.compile(
    r"^\s*(?:(?:[a-z0-9]+\s+){0,4})?"
    r"(?:(?:was|were|is|are|has been|have been|had been)\s+)?"
    r"(?:ruled\s+out|excluded|not\s+present|not\s+detected|"
    r"not\s+observed|not\s+found|false|unlikely)\b"
)


def _normalize_text(value: str) -> str:
    """Normalize text for deterministic phrase matching."""

    normalized = value.lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    return f" {normalized.strip()} "


def _is_negated(normalized_text: str, signal: str) -> bool:
    """Detect common negation immediately surrounding a matched signal."""

    normalized_signal = _normalize_text(signal).strip()

    for match in re.finditer(
        rf"(?<!\w){re.escape(normalized_signal)}(?!\w)",
        normalized_text,
    ):
        prefix = normalized_text[max(0, match.start() - 80):match.start()]
        suffix = normalized_text[match.end():match.end() + 80]

        # Negation must not cross a contrasting clause boundary.
        contrast = r"\b(?:but|however|although|whereas|yet)\b"
        prefix = re.split(contrast, prefix)[-1]
        suffix = re.split(contrast, suffix)[0]

        if _NEGATION_PREFIX.search(prefix):
            return True

        if _NEGATION_SUFFIX.search(suffix):
            return True

    return False


def _find_category_signals(
    hypothesis: str,
) -> dict[str, tuple[str, ...]]:
    """Return non-negated category signals explicitly present in a hypothesis."""

    normalized = _normalize_text(hypothesis)
    matches: dict[str, tuple[str, ...]] = {}

    for category, signals in _CATEGORY_SIGNALS.items():
        matched = tuple(
            signal
            for signal in signals
            if (
                f" {_normalize_text(signal).strip()} " in normalized
                and not _is_negated(normalized, signal)
            )
        )

        if matched:
            matches[category] = matched

    return matches


def classify_candidate(
    candidate: RCACandidate,
    evidence: IncidentEvidence | None = None,
) -> CandidateClassification:
    """Classify using the hypothesis and its linked supporting evidence."""

    classification_text = [candidate.hypothesis]
    if evidence is not None:
        events_by_id = {
            str(event.event_id): event
            for event in evidence.telemetry_events
        }
        for evidence_id in candidate.supporting_evidence_ids:
            event = events_by_id.get(str(evidence_id))
            if event is None:
                continue
            if event.service_name != candidate.service_name:
                continue
            if event.message:
                classification_text.append(event.message)

    matches = _find_category_signals(' '.join(classification_text))

    if len(matches) > 1:
        categories = tuple(sorted(matches))
        all_signals = tuple(
            signal
            for category in categories
            for signal in matches[category]
        )

        return CandidateClassification(
            candidate_id=str(candidate.candidate_id),
            service_name=candidate.service_name,
            category="UNKNOWN",
            classification_status="AMBIGUOUS",
            strategy_id=None,
            matched_signals=all_signals,
            limitations=(
                "Multiple remediation categories matched the RCA hypothesis.",
                "Further investigation is required before selecting a strategy.",
            ),
        )

    if not matches:
        return CandidateClassification(
            candidate_id=str(candidate.candidate_id),
            service_name=candidate.service_name,
            category="UNKNOWN",
            classification_status="UNSUPPORTED",
            strategy_id=None,
            matched_signals=(),
            limitations=(
                "The RCA hypothesis did not match a predefined remediation category.",
                "Investigation-only handling is required.",
            ),
        )

    category = next(iter(matches))
    matched_signals = matches[category]

    strategy = get_strategy_for_category(category)

    if strategy is None:
        return CandidateClassification(
            candidate_id=str(candidate.candidate_id),
            service_name=candidate.service_name,
            category="UNKNOWN",
            classification_status="UNSUPPORTED",
            strategy_id=None,
            matched_signals=matched_signals,
            limitations=(
                "A category signal matched, but no predefined strategy exists.",
                "Investigation-only handling is required.",
            ),
        )

    return CandidateClassification(
        candidate_id=str(candidate.candidate_id),
        service_name=candidate.service_name,
        category=category,
        classification_status="SUPPORTED",
        strategy_id=str(strategy.strategy_id),
        matched_signals=matched_signals,
        limitations=(
            "Classification is based on hypothesis text and does not verify causation.",
            "Negation detection uses deterministic text patterns and is not full natural-language understanding.",
        ),
    )
