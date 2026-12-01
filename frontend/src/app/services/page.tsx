"use client";

import { useCallback, useEffect, useState } from "react";
import AppShell from "@/components/layout/app-shell";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

interface TopologyService {
  service_name: string;
  first_seen: string;
  last_seen: string;
}

interface Dependency {
  source_service: string;
  target_service: string;
  first_seen: string;
  last_seen: string;
}

interface TopologyResponse {
  services: TopologyService[];
  dependencies: Dependency[];
}

interface ServiceStats {
  service_name: string;
  event_count: number;
  error_trace_count: number;
  average_duration_ms: number;
  last_seen: string;
}

interface ServicesResponse {
  source: string;
  service_count: number;
  services: ServiceStats[];
}

interface OverviewResponse {
  database_status: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isTopologyService(value: unknown): value is TopologyService {
  return (
    isRecord(value) &&
    typeof value.service_name === "string" &&
    typeof value.first_seen === "string" &&
    typeof value.last_seen === "string"
  );
}

function isDependency(value: unknown): value is Dependency {
  return (
    isRecord(value) &&
    typeof value.source_service === "string" &&
    typeof value.target_service === "string" &&
    typeof value.first_seen === "string" &&
    typeof value.last_seen === "string"
  );
}

function isTopologyResponse(value: unknown): value is TopologyResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.services) &&
    value.services.every(isTopologyService) &&
    Array.isArray(value.dependencies) &&
    value.dependencies.every(isDependency)
  );
}

function isServiceStats(value: unknown): value is ServiceStats {
  return (
    isRecord(value) &&
    typeof value.service_name === "string" &&
    typeof value.event_count === "number" &&
    Number.isFinite(value.event_count) &&
    typeof value.error_trace_count === "number" &&
    Number.isFinite(value.error_trace_count) &&
    typeof value.average_duration_ms === "number" &&
    Number.isFinite(value.average_duration_ms) &&
    typeof value.last_seen === "string"
  );
}

function isServicesResponse(value: unknown): value is ServicesResponse {
  return (
    isRecord(value) &&
    typeof value.source === "string" &&
    typeof value.service_count === "number" &&
    Number.isFinite(value.service_count) &&
    Array.isArray(value.services) &&
    value.services.every(isServiceStats)
  );
}

function isOverviewResponse(value: unknown): value is OverviewResponse {
  return (
    isRecord(value) && typeof value.database_status === "string"
  );
}

function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unknown";
  }

  return date.toLocaleString();
}

export default function ServicesPage() {
  const [topology, setTopology] = useState<TopologyResponse | null>(null);
  const [serviceStats, setServiceStats] = useState<ServicesResponse | null>(
    null
  );
  const [databaseStatus, setDatabaseStatus] = useState("Unknown");
  const [backendConnected, setBackendConnected] = useState(false);
  const [neo4jConnected, setNeo4jConnected] = useState(false);

  const [loading, setLoading] = useState(true);
  const [topologyError, setTopologyError] = useState("");
  const [statsError, setStatsError] = useState("");
  const [selectedServiceName, setSelectedServiceName] = useState("");

  const refreshData = useCallback(async () => {
    const results = await Promise.allSettled([
      fetch(`${API_BASE}/dashboard/topology`, { cache: "no-store" }),
      fetch(`${API_BASE}/dashboard/services`, { cache: "no-store" }),
      fetch(`${API_BASE}/dashboard/overview`, { cache: "no-store" }),
    ]);

    const topologyResult = results[0];
    if (topologyResult.status === "fulfilled") {
      try {
        if (!topologyResult.value.ok) {
          throw new Error(`HTTP ${topologyResult.value.status}`);
        }

        const data: unknown = await topologyResult.value.json();

        if (!isTopologyResponse(data)) {
          throw new Error("Invalid topology API response");
        }

        setTopology(data);
        setTopologyError("");
        setNeo4jConnected(true);
      } catch (error) {
        setTopologyError(
          error instanceof Error ? error.message : "Unable to load topology"
        );
        setNeo4jConnected(false);
      }
    } else {
      setTopologyError("Unable to connect to the topology API");
      setNeo4jConnected(false);
    }

    const statsResult = results[1];
    if (statsResult.status === "fulfilled") {
      try {
        if (!statsResult.value.ok) {
          throw new Error(`HTTP ${statsResult.value.status}`);
        }

        const data: unknown = await statsResult.value.json();

        if (!isServicesResponse(data)) {
          throw new Error("Invalid services API response");
        }

        setServiceStats(data);
        setStatsError("");
      } catch (error) {
        setStatsError(
          error instanceof Error ? error.message : "Unable to load service statistics"
        );
      }
    } else {
      setStatsError("Unable to connect to the services API");
    }

    const overviewResult = results[2];
    if (overviewResult.status === "fulfilled") {
      try {
        if (!overviewResult.value.ok) {
          throw new Error("Backend unavailable");
        }

        const data: unknown = await overviewResult.value.json();

        if (!isOverviewResponse(data)) {
          throw new Error("Invalid overview API response");
        }

        setBackendConnected(true);
        setDatabaseStatus(data.database_status);
      } catch {
        setBackendConnected(false);
        setDatabaseStatus("Unknown");
      }
    } else {
      setBackendConnected(false);
      setDatabaseStatus("Unknown");
    }

    setLoading(false);
  }, []);

  const handleRefresh = useCallback(() => {
    setLoading(true);
    setTopologyError("");
    setStatsError("");
    void refreshData();
  }, [refreshData]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void refreshData();
    }, 0);

    return () => {
      window.clearTimeout(timer);
    };
  }, [refreshData]);

  const topologyServices = topology?.services ?? [];
  const dependencies = topology?.dependencies ?? [];

  const selectedService =
    topologyServices.find(
      (service) => service.service_name === selectedServiceName
    ) ?? topologyServices[0] ?? null;

  const selectedStats =
    serviceStats?.services.find(
      (service) => service.service_name === selectedService?.service_name
    ) ?? null;

  const graphNodes = topologyServices.map((service, index) => {
    const angle =
      -Math.PI / 2 + (2 * Math.PI * index) / Math.max(topologyServices.length, 1);

    return {
      service,
      x: 450 + 175 * Math.cos(angle),
      y: 250 + 175 * Math.sin(angle),
    };
  });

  const graphNodeMap = new Map(
    graphNodes.map((node) => [node.service.service_name, node])
  );

  const selectedDependencies = selectedService
    ? dependencies.filter(
        (dependency) =>
          dependency.source_service === selectedService.service_name ||
          dependency.target_service === selectedService.service_name
      )
    : [];

  const topologyNames = new Set(
    topologyServices.map((service) => service.service_name)
  );

  const telemetryOnlyServices =
    serviceStats?.services.filter(
      (service) => !topologyNames.has(service.service_name)
    ) ?? [];

  return (
    <AppShell
      backendConnected={backendConnected}
      databaseStatus={databaseStatus}
      neo4jConnected={neo4jConnected}
      onRefresh={handleRefresh}
    >
      <div className="mx-auto max-w-[1600px] space-y-8 px-5 py-8 sm:px-8">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.18em] text-cyan-400">
              Infrastructure intelligence
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-white">
              Services & Topology
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">
              Explore observed services, their dependencies, and available
              telemetry statistics.
            </p>
          </div>

          <span className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-xs text-slate-400">
            Live API data
          </span>
        </header>

        {loading && (
          <div className="panel text-sm text-slate-400" role="status">
            Loading service and topology data...
          </div>
        )}

        {!loading && topologyError && (
          <div
            className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-4 text-sm text-amber-200"
            role="alert"
          >
            <p className="font-medium">Topology unavailable</p>
            <p className="mt-1 text-amber-200/70">{topologyError}</p>
          </div>
        )}

        {!loading && statsError && (
          <div
            className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-4 text-sm text-amber-200"
            role="alert"
          >
            <p className="font-medium">Service statistics unavailable</p>
            <p className="mt-1 text-amber-200/70">{statsError}</p>
          </div>
        )}

        {!loading && (
          <>
            <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <div className="metric-card">
                <p className="text-xs text-slate-500">Topology services</p>
                <p className="mt-3 text-3xl font-semibold text-white">
                  {topologyServices.length}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  Nodes returned by topology API
                </p>
              </div>

              <div className="metric-card">
                <p className="text-xs text-slate-500">Dependencies</p>
                <p className="mt-3 text-3xl font-semibold text-white">
                  {dependencies.length}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  Observed directed relationships
                </p>
              </div>

              <div className="metric-card">
                <p className="text-xs text-slate-500">Telemetry services</p>
                <p className="mt-3 text-3xl font-semibold text-white">
                  {serviceStats?.service_count ?? "—"}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  Returned by services API
                </p>
              </div>

              <div className="metric-card">
                <p className="text-xs text-slate-500">Telemetry-only entries</p>
                <p className="mt-3 text-3xl font-semibold text-white">
                  {telemetryOnlyServices.length}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  No matching topology node
                </p>
              </div>
            </section>

            <section className="panel" id="topology">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold text-white">
                    Interactive service topology
                  </h2>
                  <p className="mt-1 text-xs text-slate-500">
                    Select a service to inspect its observed dependencies.
                  </p>
                </div>
                <span className="text-xs text-slate-500">
                  Source: Neo4j topology API
                </span>
              </div>

              {topologyServices.length === 0 ? (
                <div className="empty-state mt-5">
                  No topology services were returned.
                </div>
              ) : (
                <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(280px,0.8fr)]">
                  <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#080d18] p-3 sm:p-5">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-medium text-slate-300">
                        Dependency graph
                      </span>
                      <span className="text-[11px] text-slate-500">
                        {topologyServices.length} nodes · {dependencies.length} edges
                      </span>
                    </div>

                    <div className="relative mx-auto w-full max-w-[900px]">
                      <svg
                        viewBox="0 0 900 500"
                        className="block h-auto w-full"
                        role="img"
                        aria-label="Service dependency graph. Arrows point from a service to the service it depends on."
                      >
                        <defs>
                          <marker
                            id="dependency-arrow"
                            markerWidth="9"
                            markerHeight="9"
                            refX="7"
                            refY="4"
                            orient="auto"
                          >
                            <path
                              d="M0,0 L8,4 L0,8"
                              fill="none"
                              stroke="#38bdf8"
                              strokeWidth="1.5"
                            />
                          </marker>
                          <marker
                            id="dependency-arrow-active"
                            markerWidth="9"
                            markerHeight="9"
                            refX="7"
                            refY="4"
                            orient="auto"
                          >
                            <path
                              d="M0,0 L8,4 L0,8"
                              fill="none"
                              stroke="#22d3ee"
                              strokeWidth="1.8"
                            />
                          </marker>
                        </defs>

                        {dependencies.map((dependency, index) => {
                          const source = graphNodeMap.get(
                            dependency.source_service
                          );
                          const target = graphNodeMap.get(
                            dependency.target_service
                          );

                          if (!source || !target) return null;

                          const dx = target.x - source.x;
                          const dy = target.y - source.y;
                          const distance = Math.sqrt(dx * dx + dy * dy) || 1;
                          const offset = 76;
                          const x1 = source.x + (dx / distance) * offset;
                          const y1 = source.y + (dy / distance) * offset;
                          const x2 = target.x - (dx / distance) * offset;
                          const y2 = target.y - (dy / distance) * offset;
                          const connected =
                            selectedService?.service_name ===
                              dependency.source_service ||
                            selectedService?.service_name ===
                              dependency.target_service;

                          return (
                            <g key={`${dependency.source_service}-${dependency.target_service}-${index}`}>
                              <line
                                x1={x1}
                                y1={y1}
                                x2={x2}
                                y2={y2}
                                stroke={connected ? "#22d3ee" : "#475569"}
                                strokeWidth={connected ? 2.8 : 1.8}
                                strokeOpacity={connected ? 1 : 0.65}
                                strokeDasharray={connected ? "none" : "5 5"}
                                markerEnd={
                                  connected
                                    ? "url(#dependency-arrow-active)"
                                    : "url(#dependency-arrow)"
                                }
                              />
                            </g>
                          );
                        })}
                      </svg>

                      {graphNodes.map((node) => {
                        const selected =
                          selectedService?.service_name ===
                          node.service.service_name;

                        const connected = selectedDependencies.some(
                          (dependency) =>
                            dependency.source_service ===
                              node.service.service_name ||
                            dependency.target_service ===
                              node.service.service_name
                        );

                        return (
                          <button
                            key={node.service.service_name}
                            type="button"
                            onClick={() =>
                              setSelectedServiceName(node.service.service_name)
                            }
                            aria-pressed={selected}
                            aria-label={`Select service ${node.service.service_name}`}
                            className={`absolute flex h-[76px] w-[76px] -translate-x-1/2 -translate-y-1/2 flex-col items-center justify-center rounded-2xl border px-1 text-center shadow-xl transition sm:h-[104px] sm:w-[104px] ${
                              selected
                                ? "border-cyan-300 bg-cyan-400/20 ring-2 ring-cyan-400/30"
                                : connected
                                  ? "border-cyan-500/50 bg-slate-900"
                                  : "border-white/15 bg-slate-900 hover:border-cyan-400/60"
                            }`}
                            style={{
                              left: `${(node.x / 900) * 100}%`,
                              top: `${(node.y / 500) * 100}%`,
                            }}
                          >
                            <span className="mb-1 h-2 w-2 rounded-full bg-cyan-400" />
                            <span className="max-w-full break-words text-[9px] font-semibold leading-tight text-white sm:text-xs">
                              {node.service.service_name}
                            </span>
                            <span className="mt-1 text-[8px] text-slate-400 sm:text-[10px]">
                              {selected ? "Selected" : "Service"}
                            </span>
                          </button>
                        );
                      })}
                    </div>

                    <div className="mt-3 flex flex-wrap gap-4 border-t border-white/[0.07] pt-3 text-[11px] text-slate-500">
                      <span className="flex items-center gap-2">
                        <span className="h-2 w-2 rounded-full bg-cyan-400" />
                        Selected service
                      </span>
                      <span>Arrow direction: depends on</span>
                    </div>
                  </div>

                  <aside className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
                    {selectedService ? (
                      <>
                        <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-cyan-400">
                          Selected service
                        </p>
                        <h3 className="mt-2 break-words text-lg font-semibold text-white">
                          {selectedService.service_name}
                        </h3>

                        <div className="mt-5 grid grid-cols-2 gap-3">
                          <div className="rounded-lg bg-white/[0.04] p-3">
                            <p className="text-[10px] text-slate-500">
                              Events
                            </p>
                            <p className="mt-1 text-xl font-semibold text-white">
                              {selectedStats?.event_count ?? "—"}
                            </p>
                          </div>
                          <div className="rounded-lg bg-white/[0.04] p-3">
                            <p className="text-[10px] text-slate-500">
                              Error traces
                            </p>
                            <p className="mt-1 text-xl font-semibold text-white">
                              {selectedStats?.error_trace_count ?? "—"}
                            </p>
                          </div>
                          <div className="rounded-lg bg-white/[0.04] p-3 col-span-2">
                            <p className="text-[10px] text-slate-500">
                              Average duration
                            </p>
                            <p className="mt-1 text-lg font-semibold text-white">
                              {selectedStats
                                ? `${selectedStats.average_duration_ms.toFixed(2)} ms`
                                : "Not available"}
                            </p>
                          </div>
                        </div>

                        <div className="mt-5 space-y-3">
                          <div>
                            <p className="text-[10px] text-slate-500">
                              First observed
                            </p>
                            <p className="mt-1 text-xs text-slate-300">
                              {formatDate(selectedService.first_seen)}
                            </p>
                          </div>
                          <div>
                            <p className="text-[10px] text-slate-500">
                              Last observed in topology
                            </p>
                            <p className="mt-1 text-xs text-slate-300">
                              {formatDate(selectedService.last_seen)}
                            </p>
                          </div>
                          {selectedStats && (
                            <div>
                              <p className="text-[10px] text-slate-500">
                                Last telemetry event
                              </p>
                              <p className="mt-1 text-xs text-slate-300">
                                {formatDate(selectedStats.last_seen)}
                              </p>
                            </div>
                          )}
                        </div>

                        <div className="mt-5 border-t border-white/[0.08] pt-4">
                          <p className="text-xs font-semibold text-white">
                            Dependencies
                          </p>
                          {selectedDependencies.length === 0 ? (
                            <p className="mt-2 text-xs text-slate-500">
                              No observed dependency relationships for this service.
                            </p>
                          ) : (
                            <div className="mt-3 space-y-3">
                              {selectedDependencies.map((dependency, index) => (
                                <div
                                  key={`${dependency.source_service}-${dependency.target_service}-${index}`}
                                  className="rounded-lg bg-white/[0.035] p-3"
                                >
                                  <p className="text-[10px] text-slate-500">
                                    {dependency.source_service ===
                                    selectedService.service_name
                                      ? "This service depends on"
                                      : "This service is depended on by"}
                                  </p>
                                  <p className="mt-1 break-words text-xs font-medium text-cyan-300">
                                    {dependency.source_service ===
                                    selectedService.service_name
                                      ? dependency.target_service
                                      : dependency.source_service}
                                  </p>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>

                        {!selectedStats && (
                          <p className="mt-4 text-[11px] text-amber-300">
                            No matching telemetry statistics are available for this topology node.
                          </p>
                        )}
                      </>
                    ) : (
                      <p className="text-sm text-slate-400">
                        Select a service node to inspect its details.
                      </p>
                    )}
                  </aside>
                </div>
              )}
            </section>

            <section className="panel">
              <h2 className="text-lg font-semibold text-white">
                Observed dependencies
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Source service depends on target service.
              </p>

              {dependencies.length === 0 ? (
                <div className="empty-state mt-5">
                  No dependency relationships were returned.
                </div>
              ) : (
                <div className="mt-5 space-y-3">
                  {dependencies.map((dependency, index) => (
                    <div
                      key={`${dependency.source_service}-${dependency.target_service}-${index}`}
                      className="flex flex-wrap items-center gap-3 rounded-lg border border-white/[0.07] bg-white/[0.02] p-3"
                    >
                      <span className="text-sm font-medium text-white">
                        {dependency.source_service}
                      </span>
                      <span className="text-xs text-cyan-400">
                        depends on →
                      </span>
                      <span className="text-sm font-medium text-white">
                        {dependency.target_service}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="panel">
              <h2 className="text-lg font-semibold text-white">
                Telemetry-only services
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Statistics entries that do not currently have a matching
                topology node. They are not added to the dependency graph.
              </p>

              {statsError ? (
                <div className="empty-state mt-5">
                  Statistics could not be loaded.
                </div>
              ) : telemetryOnlyServices.length === 0 ? (
                <div className="empty-state mt-5">
                  No additional telemetry-only services.
                </div>
              ) : (
                <div className="mt-5 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-slate-500">
                      <tr className="border-b border-white/[0.08]">
                        <th className="py-3 pr-4 font-medium">Service</th>
                        <th className="py-3 pr-4 font-medium">Events</th>
                        <th className="py-3 pr-4 font-medium">Error traces</th>
                        <th className="py-3 pr-4 font-medium">
                          Avg duration
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {telemetryOnlyServices.map((service) => (
                        <tr
                          key={service.service_name}
                          className="border-b border-white/[0.05] last:border-0"
                        >
                          <td className="py-3 pr-4 text-slate-200">
                            {service.service_name}
                          </td>
                          <td className="py-3 pr-4 text-slate-300">
                            {service.event_count}
                          </td>
                          <td className="py-3 pr-4 text-slate-300">
                            {service.error_trace_count}
                          </td>
                          <td className="py-3 pr-4 text-slate-300">
                            {service.average_duration_ms.toFixed(2)} ms
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </AppShell>
  );
}




