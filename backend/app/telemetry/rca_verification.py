"""Deterministic evidence checks for service availability RCA."""

from dataclasses import dataclass

from .incident import IncidentEvidence
from .rca_models import RCACandidate


@dataclass(frozen=True, slots=True)
class AvailabilityEvidenceCheck:
    corroborated: bool
    evidence_ids: tuple[str, ...]
    reason: str


def _has_http_503(event) -> bool:
    values = [
        event.attributes[key]
        for key in (
            "http.response.status_code",
            "http.status_code",
        )
        if key in event.attributes
    ]

    return bool(values) and all(
        str(value) == "503" for value in values
    )


def check_availability_evidence(
    evidence: IncidentEvidence,
    candidate: RCACandidate,
) -> AvailabilityEvidenceCheck:

    def insufficient(reason: str):
        return AvailabilityEvidenceCheck(
            corroborated=False,
            evidence_ids=(),
            reason=reason,
        )

    if evidence.evidence_status != "AVAILABLE":
        return insufficient("Evidence is not fully available.")

    if evidence.topology is None:
        return insufficient("Service topology is unavailable.")

    if candidate.contradictory_evidence_ids:
        return insufficient(
            "Contradictory evidence requires review."
        )

    incident_service = evidence.incident.service_name
    target_service = candidate.service_name

    dependency_exists = any(
        edge.source_service == incident_service
        and edge.target_service == target_service
        for edge in evidence.topology.dependencies
    )

    if not dependency_exists:
        return insufficient(
            "Direct upstream dependency was not established."
        )

    supporting_ids = {
        str(value)
        for value in candidate.supporting_evidence_ids
    }

    events = [
        event
        for event in evidence.telemetry_events
        if evidence.incident.start_time
        <= event.timestamp
        <= evidence.incident.end_time
    ]

    target_errors = [
        event
        for event in events
        if event.service_name == target_service
        and event.event_type == "trace"
        and event.status == "ERROR"
        and event.trace_id
        and event.span_id
        and event.parent_span_id
        and str(event.event_id) in supporting_ids
        and _has_http_503(event)
    ]

    caller_errors = [
        event
        for event in events
        if event.service_name == incident_service
        and event.event_type == "trace"
        and event.status == "ERROR"
        and event.trace_id
        and event.span_id
    ]

    for target in target_errors:
        for caller in caller_errors:
            if (
                target.trace_id == caller.trace_id
                and target.parent_span_id == caller.span_id
            ):
                return AvailabilityEvidenceCheck(
                    corroborated=True,
                    evidence_ids=(
                        str(target.event_id),
                        str(caller.event_id),
                    ),
                    reason=(
                        "A direct dependency returned HTTP 503 "
                        "and a linked caller span recorded an error."
                    ),
                )

    return insufficient(
        "No matching HTTP 503 dependency and caller "
        "error spans were found."
    )


@dataclass(frozen=True, slots=True)
class AvailabilityConsistencyCheck:
    score: float | None
    reason: str


def assess_availability_consistency(
    evidence: IncidentEvidence,
    candidate: RCACandidate,
) -> AvailabilityConsistencyCheck:

    check = check_availability_evidence(
        evidence,
        candidate,
    )

    if not check.corroborated:
        return AvailabilityConsistencyCheck(
            score=None,
            reason=check.reason,
        )

    events = [
        event
        for event in evidence.telemetry_events
        if evidence.incident.start_time
        <= event.timestamp
        <= evidence.incident.end_time
    ]

    target_id, caller_id = check.evidence_ids

    targets = [
        event for event in events
        if str(event.event_id) == target_id
    ]

    callers = [
        event for event in events
        if str(event.event_id) == caller_id
    ]

    if len(targets) != 1 or len(callers) != 1:
        return AvailabilityConsistencyCheck(
            score=None,
            reason="Evidence identifiers are ambiguous.",
        )

    target = targets[0]
    caller = callers[0]

    if target.span_id == caller.span_id:
        return AvailabilityConsistencyCheck(
            score=None,
            reason="Dependency and caller spans are not distinct.",
        )

    related_events = [
        event for event in events
        if event.trace_id == target.trace_id
    ]

    contradiction_terms = (
        "not reproducible",
        "failure ruled out",
        "dependency healthy",
    )

    for event in related_events:

        if event.event_type == "trace":

            if event.span_id == target.span_id:
                if (
                    event.service_name != target.service_name
                    or event.status != "ERROR"
                    or event.parent_span_id != caller.span_id
                    or not _has_http_503(event)
                ):
                    return AvailabilityConsistencyCheck(
                        score=0.0,
                        reason="Conflicting dependency span evidence.",
                    )

            if event.span_id == caller.span_id:
                if (
                    event.service_name != caller.service_name
                    or event.status != "ERROR"
                ):
                    return AvailabilityConsistencyCheck(
                        score=0.0,
                        reason="Conflicting caller span evidence.",
                    )

        if (
            event.event_type == "log"
            and event.service_name in {
                target.service_name,
                caller.service_name,
            }
        ):
            message = (event.message or "").lower()

            if any(
                term in message
                for term in contradiction_terms
            ):
                return AvailabilityConsistencyCheck(
                    score=0.0,
                    reason="Explicit conflicting log evidence.",
                )

    return AvailabilityConsistencyCheck(
        score=100.0,
        reason=(
            "The linked HTTP 503 dependency and caller "
            "error spans passed the bounded consistency "
            "checks. No conflicts were detected within "
            "the examined trace evidence. This does not "
            "establish global consistency or causation."
        ),
    )
def verify_availability_candidate(
    evidence: IncidentEvidence,
    candidate: RCACandidate,
) -> RCACandidate:
    """Verify a bounded, corroborated dependency availability failure."""

    if candidate.verification_status != "HYPOTHESIS":
        return candidate

    if evidence.evidence_status != "AVAILABLE":
        return candidate

    if candidate.contradictory_evidence_ids:
        return candidate

    confidence = candidate.confidence_assessment

    if confidence is None or confidence.confidence_level != "HIGH":
        return candidate

    quality = confidence.evidence_quality

    required_dimensions = (
        "direct_fault_evidence",
        "topology_relevance",
        "evidence_coverage",
        "evidence_consistency",
    )

    if any(
        quality.get(name) != 100.0
        for name in required_dimensions
    ):
        return candidate

    if (quality.get("cross_source_corroboration") or 0) < 50:
        return candidate

    events = [
        event
        for event in evidence.telemetry_events
        if evidence.incident.start_time
        <= event.timestamp
        <= evidence.incident.end_time
    ]

    event_ids = [str(event.event_id) for event in events]

    if len(event_ids) != len(set(event_ids)):
        return candidate

    supporting_ids = {
        str(value)
        for value in candidate.supporting_evidence_ids
    }

    trace_ids = {
        event.trace_id
        for event in events
        if event.service_name == candidate.service_name
        and event.event_type == "trace"
        and event.status == "ERROR"
        and event.trace_id
        and str(event.event_id) in supporting_ids
        and _has_http_503(event)
    }

    verified_traces = set()
    verified_evidence_ids = set()
    linked_fault_log = False

    for trace_id in sorted(trace_ids):
        trace_events = [
            event
            for event in events
            if event.trace_id == trace_id
        ]

        scoped_evidence = evidence.model_copy(
            update={"telemetry_events": trace_events}
        )

        check = check_availability_evidence(
            scoped_evidence,
            candidate,
        )

        if not check.corroborated:
            continue

        consistency = assess_availability_consistency(
            scoped_evidence,
            candidate,
        )

        if consistency.score != 100.0:
            return candidate

        verified_traces.add(trace_id)
        verified_evidence_ids.update(check.evidence_ids)

        for event in trace_events:
            if (
                event.event_type == "log"
                and event.service_name == candidate.service_name
                and str(event.event_id) in supporting_ids
            ):
                message = (event.message or "").lower()

                if event.status == "ERROR" or any(
                    term in message
                    for term in (
                        "unavailable",
                        "service outage",
                        "http 503",
                    )
                ):
                    linked_fault_log = True

    if len(verified_traces) < 2 or not linked_fault_log:
        return candidate

    updated_support = list(candidate.supporting_evidence_ids)

    for event in events:
        key = str(event.event_id)

        if key in verified_evidence_ids and key not in supporting_ids:
            updated_support.append(event.event_id)
            supporting_ids.add(key)

    return RCACandidate.model_validate({
        **candidate.model_dump(),
        "verification_status": "VERIFIED",
        "hypothesis": (
            f"Telemetry verifies an observed availability failure "
            f"in {candidate.service_name} affecting "
            f"{evidence.incident.service_name} across multiple "
            "linked request traces. The underlying technical "
            "cause remains unconfirmed."
        ),
        "supporting_evidence_ids": updated_support,
        "limitations": [
            *candidate.limitations,
            "Verification is limited to the observed dependency "
            "availability failure within the investigated evidence.",
            "Verification does not authorize remediation execution.",
        ],
    })