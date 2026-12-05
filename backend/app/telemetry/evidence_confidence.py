"""Evidence quality assessment for RCA candidates.

Scores describe evidence strength, not probabilities of causation.
"""

# Standard library import: used to verify that the final score is a
# normal number (not NaN or infinity).
from math import isfinite

# Checks whether availability-related evidence is consistent with the
# candidate. Used when no explicit contradictory evidence IDs exist.
from backend.app.telemetry.rca_verification import (
    assess_availability_consistency,
)
# Container for all evidence collected for a single incident.
from backend.app.telemetry.incident import IncidentEvidence
# Common (normalized) format for a single telemetry event.
from backend.app.telemetry.normalized import NormalizedTelemetry
# RCA data models:
#   CONFIDENCE_DIMENSIONS        -> names of the quality dimensions
#   EvidenceConfidenceAssessment -> result returned by this module
#   RCACandidate                 -> a possible root cause being assessed
from backend.app.telemetry.rca_models import (
    CONFIDENCE_DIMENSIONS,
    EvidenceConfidenceAssessment,
    RCACandidate,
)

# ---------------------------------------------------------------------------
# Scoring weights
# ---------------------------------------------------------------------------
# Relative importance of each evidence quality dimension in the final score.
# The weights add up to 1.0, so the weighted score stays on a 0-100 scale.
WEIGHTS = {
    # Errors emitted by the candidate service itself (most important).
    "direct_fault_evidence": 0.30,
    # Whether those errors occurred before or at the incident time.
    "temporal_relevance": 0.20,
    # Whether the candidate is connected to the incident service.
    "topology_relevance": 0.15,
    # Whether more than one telemetry type shows the fault.
    "cross_source_corroboration": 0.15,
    # How many of the expected evidence sources were available.
    "evidence_coverage": 0.10,
    # Whether anything contradicts the candidate.
    "evidence_consistency": 0.10,
}

# ---------------------------------------------------------------------------
# Keyword lists
# ---------------------------------------------------------------------------
# If a log message contains any of these terms, the log is treated as an error.
# Matching is done on the lowercased message.
ERROR_TERMS = (
    "error",
    "failed",
    "failure",
    "exception",
    "timeout",
    "unavailable",
    "connection refused",
)

# If a contradicting event contains any of these terms, the contradiction
# is considered severe and the consistency score drops to zero.
SEVERE_CONTRADICTION_TERMS = (
    "not reproducible",
    "failure ruled out",
    "dependency healthy",
)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------
def _event_key(event_id: object) -> str:
    # Convert every event ID to a string so that IDs of different types
    # can be compared reliably.
    return str(event_id)


def _is_error(event: NormalizedTelemetry) -> bool:
    # Rule 1: an explicit ERROR status (case-insensitive) is always an error.
    if (event.status or "").upper() == "ERROR":
        return True
    # Rule 2: for logs, also search the message text for error keywords.
    if event.event_type == "log":
        # A missing message is treated as an empty string.
        message = (event.message or "").lower()
        return any(term in message for term in ERROR_TERMS)
    # Everything else is not considered an error.
    return False


def _unique_events(
    events: list[NormalizedTelemetry],
) -> list[NormalizedTelemetry]:
    """Deduplicate by event ID so repeated references do not inflate scores."""
    # Dictionary keyed by event ID; insertion order is preserved.
    unique = {}
    for event in events:
        # setdefault keeps only the first occurrence of each ID.
        unique.setdefault(_event_key(event.event_id), event)
    return list(unique.values())


# ---------------------------------------------------------------------------
# Main assessment function
# ---------------------------------------------------------------------------
def assess_evidence_confidence(
    evidence: IncidentEvidence,
    candidate: RCACandidate,
) -> EvidenceConfidenceAssessment:
    """Assess evidence quality for one existing RCA candidate.

    This function does not modify the candidate or its D2.5 ranking score.
    """
    # -----------------------------------------------------------------------
    # Step 1: Prepare the events
    # -----------------------------------------------------------------------
    # Remove duplicate telemetry events first.
    events = _unique_events(evidence.telemetry_events)
    # Keep only the events emitted by the candidate service.
    candidate_events = [
        event for event in events
        if event.service_name == candidate.service_name
    ]

    # IDs of the events that the candidate lists as supporting evidence.
    supporting_ids = {
        _event_key(value) for value in candidate.supporting_evidence_ids
    }
    # Events that are both from the candidate service and marked as supporting.
    supported_candidate_events = [
        event for event in candidate_events
        if _event_key(event.event_id) in supporting_ids
    ]
    # IDs of the events that the candidate lists as contradicting evidence.
    contradictory_ids = {
        _event_key(value) for value in candidate.contradictory_evidence_ids
    }

    # Human-readable notes about weaknesses in the available evidence.
    limitations: list[str] = []
    # Warn if supporting IDs exist but none match the candidate's own events.
    if candidate_events and supporting_ids and not supported_candidate_events:
        limitations.append(
            "Candidate supporting evidence IDs did not match telemetry "
            "events emitted by the candidate service."
        )

    # Start every dimension as None, meaning "not assessed".
    quality: dict[str, float | None] = {
        name: None for name in CONFIDENCE_DIMENSIONS
    }

    # -----------------------------------------------------------------------
    # Step 2: Direct fault evidence
    # -----------------------------------------------------------------------
    # Direct evidence is assessable when candidate telemetry exists.
    if candidate_events:
        # Supporting events from this service that actually show an error.
        direct_errors = [
            event for event in supported_candidate_events if _is_error(event)
        ]
        # All-or-nothing score: at least one error gives full marks.
        quality["direct_fault_evidence"] = (
            100.0 if direct_errors else 0.0
        )
    else:
        # No telemetry at all: leave the score as None and record why.
        limitations.append(
            "No telemetry directly emitted by the candidate service was available."
        )

    # -----------------------------------------------------------------------
    # Step 3: Temporal relevance
    # -----------------------------------------------------------------------
    # Temporal relevance requires a temporal result and relevant events.
    if evidence.temporal_analysis is not None:
        # Lookup table: event ID -> its temporal analysis result.
        temporal_by_id = {
            _event_key(item.event_id): item
            for item in evidence.temporal_analysis.events
        }
        # Supporting error events that also have timing information.
        relevant_errors = [
            event for event in supported_candidate_events
            if _is_error(event)
            and _event_key(event.event_id) in temporal_by_id
        ]
        if relevant_errors:
            # Collect where these errors fall relative to the incident.
            positions = {
                temporal_by_id[_event_key(event.event_id)].position
                for event in relevant_errors
            }
            # Errors BEFORE or AT the incident are considered relevant.
            quality["temporal_relevance"] = (
                100.0 if positions & {"BEFORE", "AT"} else 0.0
            )
        elif candidate_events:
            # Telemetry exists, but no timed supporting error was found.
            quality["temporal_relevance"] = 0.0
        else:
            limitations.append(
                "Temporal relevance could not be assessed without candidate telemetry."
            )
    else:
        limitations.append("Temporal analysis was unavailable.")

    # -----------------------------------------------------------------------
    # Step 4: Topology relevance
    # -----------------------------------------------------------------------
    # Topology is context only; it cannot establish that a service is faulty.
    if evidence.topology is not None:
        # All services present in the topology.
        known_services = {
            item.service_name for item in evidence.topology.services
        }
        # All dependency edges as (source, target) pairs.
        dependency_pairs = {
            (edge.source_service, edge.target_service)
            for edge in evidence.topology.dependencies
        }
        incident_service = evidence.incident.service_name
        candidate_name = candidate.service_name
        # The candidate must be a known service AND be related to the
        # incident: same service, a direct dependency in either direction,
        # or listed as upstream / downstream.
        related = (
            candidate_name in known_services
            and (
                candidate_name == incident_service
                or (incident_service, candidate_name) in dependency_pairs
                or (candidate_name, incident_service) in dependency_pairs
                or candidate_name in evidence.upstream_dependencies
                or candidate_name in evidence.downstream_impact
            )
        )
        quality["topology_relevance"] = 100.0 if related else 0.0
    else:
        limitations.append("Topology was unavailable.")

    # -----------------------------------------------------------------------
    # Step 5: Cross-source corroboration
    # -----------------------------------------------------------------------
    # Corroboration requires distinct telemetry types, not duplicate IDs.
    if candidate_events:
        # Distinct telemetry types that contain a supporting error.
        types_with_faults = {
            event.event_type
            for event in supported_candidate_events
            if _is_error(event)
        }
        # Scoring: 0 or 1 type -> 0, 2 types -> 50, 3 or more -> 100.
        quality["cross_source_corroboration"] = min(
            100.0, max(0.0, (len(types_with_faults) - 1) * 50.0)
        )
        # Fewer than two types means corroboration is weak.
        if len(types_with_faults) < 2:
            limitations.append(
                "Independent cross-source corroboration was limited."
            )
    else:
        limitations.append(
            "Cross-source corroboration could not be assessed."
        )


    
    # -----------------------------------------------------------------------
    # Step 6: Evidence coverage
    # -----------------------------------------------------------------------
         # Coverage is based on whether relevant source categories are available.
    available_sources = 0
    # Two source categories are checked: telemetry and topology.
    total_sources = 2

    # Telemetry counts only if it is not marked unavailable and has events.
    if "telemetry" not in evidence.unavailable_sources and evidence.telemetry_events:
        available_sources += 1
    # Topology counts only if it is not marked unavailable and is present.
    if (
        "topology" not in evidence.unavailable_sources
        and evidence.topology is not None
    ):
        available_sources += 1

    # Convert the ratio into a percentage: 0, 50 or 100.
    quality["evidence_coverage"] = (
        available_sources / total_sources * 100.0
    )

    # -----------------------------------------------------------------------
    # Step 7: Evidence consistency
    # -----------------------------------------------------------------------
    # Assess only explicit, traceable contradictions. Do not infer them
    # from missing telemetry or a healthy event alone.
    if contradictory_ids:
        # Find the actual events behind the contradictory IDs. All services
        # are searched here, not only the candidate service.
        conflicting = [
            event for event in events
            if _event_key(event.event_id) in contradictory_ids
        ]
        if conflicting:
            # Severe if any conflicting message contains a severe term.
            severe = any(
                any(
                    term in (event.message or "").lower()
                    for term in SEVERE_CONTRADICTION_TERMS
                )
                for event in conflicting
            )
            # Severe contradiction -> 0, otherwise a partial score of 50.
            quality["evidence_consistency"] = 0.0 if severe else 50.0
            if severe:
                limitations.append(
                    "Explicit contradictory evidence requires investigation."
                )
        else:
            # IDs were given but could not be found, so score stays None.
            limitations.append(
                "Contradictory evidence IDs could not be matched to retrieved events."
            )
    else:
        # No explicit contradictions: run the availability consistency check.
        consistency_check = assess_availability_consistency(
            evidence,
            candidate,
        )

        # The score may be None if the check could not decide.
        quality["evidence_consistency"] = (
            consistency_check.score
        )

        if consistency_check.score is None:
            limitations.append(
                "No explicit contradiction assessment was available; "
                "absence of recorded contradictions does not establish consistency."
            )

        # Always record the reason returned by the check.
        limitations.append(consistency_check.reason)

    # -----------------------------------------------------------------------
    # Step 8: Final weighted score
    # -----------------------------------------------------------------------
    # Dimensions that are None contribute 0 to the total.
    weighted_score = sum(
        (quality[name] or 0.0) * WEIGHTS[name]
        for name in CONFIDENCE_DIMENSIONS
    )
    # Clamp to the 0-100 range and round to two decimal places.
    score = round(max(0.0, min(100.0, weighted_score)), 2)

    # -----------------------------------------------------------------------
    # Step 9: Decide the confidence level
    # -----------------------------------------------------------------------
    # Pull out the values needed for the HIGH eligibility check.
    coverage = quality["evidence_coverage"] or 0.0
    direct = quality["direct_fault_evidence"]
    corroboration = quality["cross_source_corroboration"]
    consistency = quality["evidence_consistency"]

    # A high score alone is not enough for HIGH confidence;
    # every condition below must also be satisfied.
    high_eligible = (
        score >= 70.0
        and coverage >= 70.0
        and direct is not None
        and direct >= 60.0
        and corroboration is not None
        and corroboration >= 50.0
        and consistency is not None
        and consistency > 0.0
    )

    # Below 40 -> LOW. Below 70, or not eligible -> MODERATE. Otherwise HIGH.
    if score < 40.0:
        level = "LOW"
    elif score < 70.0 or not high_eligible:
        level = "MODERATE"
    else:
        level = "HIGH"

    # Safety check against an invalid numeric result.
    if not isfinite(score):
        raise ValueError("Calculated confidence score must be finite")

    # -----------------------------------------------------------------------
    # Step 10: Return the assessment
    # -----------------------------------------------------------------------
    # Limitations are de-duplicated and sorted for stable output.
    return EvidenceConfidenceAssessment(
        confidence_score=score,
        confidence_level=level,
        evidence_quality=quality,
        confidence_limitations=sorted(set(limitations)),
    )
