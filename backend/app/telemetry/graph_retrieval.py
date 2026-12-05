"""Bounded graph evidence retrieval for RCA candidate explanations."""

# Standard library: deque is an efficient queue for breadth-first search,
# and Any is used for loosely typed dictionary values.
from collections import deque
from typing import Any

# Topology model containing the known services and their dependencies.
from backend.app.telemetry.topology import TopologyResponse


# ---------------------------------------------------------------------------
# Graph evidence retrieval
# ---------------------------------------------------------------------------
def retrieve_candidate_graph_evidence(
    topology: TopologyResponse | None,
    incident_service: str,
    candidate_service: str,
    max_depth: int = 3,
) -> dict[str, Any]:
    """Find a shortest path using actual edges in the retrieved topology.

    A directed edge A -> B means A depends on B. Paths may be traversed
    in either direction to describe relationships, but each returned edge
    retains its actual direction. A path describes topology, not causation.
    """
    # Step 1: Validate input. At least one edge must be allowed in a path.
    if max_depth < 1:
        raise ValueError("max_depth must be at least 1")

    # Step 2: Without topology there is nothing to search, so report that.
    if topology is None:
        return {
            "status": "TOPOLOGY_UNAVAILABLE",
            "incident_service": incident_service,
            "candidate_service": candidate_service,
            "path_services": [],
            "path_edges": [],
            "relationship": "UNKNOWN",
        }

    # Step 3: Collect the names of all services present in the topology.
    known_services = {
        service.service_name for service in topology.services
    }

    # Both services must exist in the topology before a path can be searched.
    if (
        incident_service not in known_services
        or candidate_service not in known_services
    ):
        return {
            "status": "SERVICE_NOT_IN_TOPOLOGY",
            "incident_service": incident_service,
            "candidate_service": candidate_service,
            "path_services": [],
            "path_edges": [],
            "relationship": "UNKNOWN",
        }

    # Step 4: If the candidate is the incident service itself, the path is
    # just that one service and it has no edges.
    if incident_service == candidate_service:
        return {
            "status": "FOUND",
            "incident_service": incident_service,
            "candidate_service": candidate_service,
            "path_services": [incident_service],
            "path_edges": [],
            "relationship": "INCIDENT_SERVICE",
        }

    # Step 5: Build an adjacency list.
    # Each entry is: service -> [(neighbor, original edge, traversal direction)]
    adjacency: dict[str, list[tuple[str, Any, str]]] = {}

    # Every edge is added twice so it can be walked in both directions.
    for edge in topology.dependencies:
        # Walking from source to target follows the dependency direction.
        adjacency.setdefault(edge.source_service, []).append(
            (edge.target_service, edge, "WITH_DEPENDENCY_DIRECTION")
        )
        # Walking from target to source goes against the dependency direction.
        adjacency.setdefault(edge.target_service, []).append(
            (edge.source_service, edge, "AGAINST_DEPENDENCY_DIRECTION")
        )

    # Sort neighbors so that the search order, and therefore the chosen
    # path, is deterministic.
    for neighbors in adjacency.values():
        neighbors.sort(key=lambda item: (item[0], item[1].source_service,
                                         item[1].target_service))

    # Search from the candidate toward the incident, without exceeding
    # max_depth edges. Visited nodes prevent cycles.
    # Each queue item holds: (current service, services so far, edges so far).
    queue = deque([(candidate_service, [candidate_service], [])])
    visited = {candidate_service}

    # Step 6: Breadth-first search. Shorter paths are explored first, so the
    # first path that reaches the incident service is a shortest one.
    while queue:
        # Take the oldest item from the queue.
        current, path_services, path_edges = queue.popleft()
        # Depth is the number of edges already used in this path.
        depth = len(path_edges)

        # Do not extend paths that have reached the depth limit.
        if depth >= max_depth:
            continue

        # Examine every service connected to the current one.
        for neighbor, edge, traversal in adjacency.get(current, []):
            # Skip services that were already reached.
            if neighbor in visited:
                continue

            # Create new lists so that other queued paths are not modified.
            next_services = path_services + [neighbor]
            next_edges = path_edges + [
                {
                    # Source and target keep the real direction of the dependency.
                    "source_service": edge.source_service,
                    "target_service": edge.target_service,
                    # Timestamps are converted to ISO 8601 strings.
                    "first_seen": edge.first_seen.isoformat(),
                    "last_seen": edge.last_seen.isoformat(),
                    # Records which way this edge was walked during the search.
                    "traversal": traversal,
                }
            ]

            # Step 7: The incident service was reached, so return this path.
            if neighbor == incident_service:
                # One edge means a direct dependency; more means an indirect one.
                relationship = (
                    "DIRECT_DEPENDENCY"
                    if len(next_edges) == 1
                    else "INDIRECT_DEPENDENCY"
                )
                return {
                    "status": "FOUND",
                    "incident_service": incident_service,
                    "candidate_service": candidate_service,
                    "path_services": next_services,
                    "path_edges": next_edges,
                    "relationship": relationship,
                }

            # Mark the neighbor as visited and queue it for further exploration.
            visited.add(neighbor)
            queue.append((neighbor, next_services, next_edges))

    # Step 8: The search ended without finding a path within max_depth.
    return {
        "status": "NO_PATH_FOUND",
        "incident_service": incident_service,
        "candidate_service": candidate_service,
        "path_services": [],
        "path_edges": [],
        "relationship": "UNKNOWN",
    }
