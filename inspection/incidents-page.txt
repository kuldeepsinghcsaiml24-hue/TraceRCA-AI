"use client";

import { useCallback, useEffect, useState } from "react";
import AppShell from "@/components/layout/app-shell";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

type JobStatus = "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED";

interface Candidate {
  candidate_id: string;
  service_name: string;
  hypothesis: string;
  ranking_score: number;
  score_breakdown: Record<string, number>;
  supporting_evidence_ids: Array<number | string>;
  contradictory_evidence_ids: Array<number | string>;
  limitations: string[];
  verification_status: string;
  confidence_assessment?: {
    confidence_score: number;
    confidence_level: string;
    evidence_quality: Record<string, number | null>;
    confidence_limitations: string[];
  } | null;
}

interface RankingReason {
  factor: string;
  label: string;
  component_score: number;
}

interface EvidenceSummary {
  evidence_id: number | string;
  event_type: "trace" | "log" | "metric";
  service_name: string;
  timestamp: string;
  operation_name: string | null;
  status: "UNSET" | "OK" | "ERROR" | null;
  message: string | null;
  metric_name: string | null;
  metric_value: number | null;
  trace_id: string | null;
  span_id: string | null;
  parent_span_id: string | null;
}

interface TemporalContext {
  evidence_id: number | string;
  position: "BEFORE" | "AT" | "AFTER" | "UNCLASSIFIED";
  seconds_from_anomaly: number | null;
}

interface GraphPathEdge {
  source_service: string;
  target_service: string;
  first_seen: string;
  last_seen: string;
  traversal: "WITH_DEPENDENCY_DIRECTION" | "AGAINST_DEPENDENCY_DIRECTION";
}

interface CandidateGraphEvidence {
  status:
    | "TOPOLOGY_UNAVAILABLE"
    | "SERVICE_NOT_IN_TOPOLOGY"
    | "NO_PATH_FOUND"
    | "FOUND";
  incident_service: string;
  candidate_service: string;
  path_services: string[];
  path_edges: GraphPathEdge[];
  relationship:
    | "UNKNOWN"
    | "INCIDENT_SERVICE"
    | "DIRECT_DEPENDENCY"
    | "INDIRECT_DEPENDENCY";
}

interface GraphContext {
  incident_service: string;
  candidate_relationship:
    | "INCIDENT_SERVICE"
    | "UPSTREAM_DEPENDENCY"
    | "DOWNSTREAM_SERVICE"
    | "OTHER_OR_UNKNOWN";
  upstream_dependencies: string[];
  downstream_impact: string[];
  topology_available: boolean;
  candidate_graph_evidence: CandidateGraphEvidence;
  interpretation: string;
}

interface CandidateExplanation {
  candidate_id: string;
  service_name: string;
  hypothesis: string;
  verification_status: string;
  ranking_score: number;
  score_breakdown: Record<string, number>;
  ranking_reasons: RankingReason[];
  supporting_evidence: EvidenceSummary[];
  contradictory_evidence: EvidenceSummary[];
  unresolved_supporting_evidence_ids: string[];
  unresolved_contradictory_evidence_ids: string[];
  temporal_context: TemporalContext[];
  graph_context: GraphContext;
  upstream_dependencies: string[];
  downstream_impact: string[];
  confidence_assessment: Candidate["confidence_assessment"];
  limitations: string[];
  interpretation: string;
}

interface RCAResult {
  incident_id: string;
  evidence?: {
    evidence_status?: string;
    telemetry_events?: Array<{
      event_type: "trace" | "log" | "metric";
      service_name: string;
      timestamp: string;
    }>;
    correlations?: Array<{
      correlation_type: string;
      strength: string;
    }>;
    temporal_analysis?: {
      anomaly_timestamp?: string | null;
      events_before_anomaly?: Array<number | string>;
      events_at_anomaly?: Array<number | string>;
      events_after_anomaly?: Array<number | string>;
      unclassified_events?: Array<number | string>;
      limitations?: string[];
    } | null;
    topology?: unknown | null;
    unavailable_sources?: string[];
    upstream_dependencies?: string[];
    downstream_impact?: string[];
  };
  root_cause_analysis: {
    evidence_status: string;
    investigation_status: string;
    candidates: Candidate[];
    limitations: string[];
  };
  explanations?: {
    candidate_explanations?: CandidateExplanation[];
    limitations?: string[];
  };
  disclaimer?: string;
}

interface Job {
  job_id: string;
  incident_id: string;
  status: JobStatus;
  created_at?: string;
  updated_at?: string;
  result: RCAResult | null;
  error: string | null;
}

interface Submission {
  job_id: string;
  incident_id: string;
  status: "QUEUED";
  status_url: string;
  result_url: string;
}

interface Overview {
  database_status: string;
}

function isSubmission(value: unknown): value is Submission {
  if (!value || typeof value !== "object") return false;

  const data = value as Record<string, unknown>;

  return (
    typeof data.job_id === "string" &&
    typeof data.incident_id === "string" &&
    data.status === "QUEUED" &&
    typeof data.status_url === "string" &&
    typeof data.result_url === "string"
  );
}

function isJobStatus(value: unknown): value is Job {
  if (!value || typeof value !== "object") return false;

  const data = value as Record<string, unknown>;

  return (
    typeof data.job_id === "string" &&
    typeof data.incident_id === "string" &&
    ["QUEUED", "RUNNING", "COMPLETED", "FAILED"].includes(
      String(data.status),
    ) &&
    (data.result === null || typeof data.result === "object") &&
    (data.error === null || typeof data.error === "string")
  );
}



function EvidenceOverview({ evidence }: { evidence?: RCAResult["evidence"] }) {
  const events = evidence?.telemetry_events ?? [];
  const correlations = evidence?.correlations ?? [];
  const temporal = evidence?.temporal_analysis;
  const unavailable = evidence?.unavailable_sources ?? [];

  const traceCount = events.filter((event) => event.event_type === "trace").length;
  const logCount = events.filter((event) => event.event_type === "log").length;
  const metricCount = events.filter((event) => event.event_type === "metric").length;
  const serviceCount = new Set(events.map((event) => event.service_name)).size;

  const sources = [
    {
      name: "Telemetry",
      status: unavailable.includes("telemetry")
        ? "Unavailable"
        : events.length > 0
          ? "Available"
          : "No events",
      detail: unavailable.includes("telemetry")
        ? "Telemetry retrieval failed"
        : events.length > 0
          ? `${events.length} retrieved events`
          : "No telemetry events retrieved",
    },
    {
      name: "Service topology",
      status: unavailable.includes("topology")
        ? "Unavailable"
        : evidence?.topology != null
          ? "Available"
          : "No data",
      detail: evidence?.topology != null
        ? "Topology data returned"
        : unavailable.includes("topology")
          ? "Retrieval unavailable"
          : "No topology data returned",
    },
  ];

  const temporalCounts = [
    { label: "Before anomaly", count: temporal?.events_before_anomaly?.length ?? 0 },
    { label: "At anomaly", count: temporal?.events_at_anomaly?.length ?? 0 },
    { label: "After anomaly", count: temporal?.events_after_anomaly?.length ?? 0 },
    { label: "Unclassified", count: temporal?.unclassified_events?.length ?? 0 },
  ];

  return (
    <section className="rounded-xl border border-white/[0.08] bg-white/[0.025] p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
            Evidence intelligence
          </p>
          <h4 className="mt-1 text-base font-semibold text-white">
            Investigation evidence overview
          </h4>
          <p className="mt-1 text-xs text-slate-400">
            Retrieved telemetry, source availability and derived analysis.
          </p>
        </div>
        <span className="rounded-lg border border-white/[0.08] bg-white/[0.05] px-3 py-2 text-xs font-semibold text-slate-200">
          {evidence?.evidence_status ?? "NOT REPORTED"}
        </span>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: "Total events", value: events.length },
          { label: "Services observed", value: serviceCount },
          { label: "Correlations", value: correlations.length },
          { label: "Dependencies", value: (evidence?.upstream_dependencies?.length ?? 0) + (evidence?.downstream_impact?.length ?? 0) },
        ].map((item) => (
          <div key={item.label} className="rounded-lg border border-white/[0.07] bg-black/20 p-3">
            <p className="text-xs text-slate-500">{item.label}</p>
            <p className="mt-2 text-2xl font-semibold tabular-nums text-white">{item.value}</p>
          </div>
        ))}
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <div>
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Telemetry breakdown
          </h5>
          <div className="mt-3 space-y-3">
            {[
              { label: "Traces", count: traceCount },
              { label: "Logs", count: logCount },
              { label: "Metrics", count: metricCount },
            ].map((item) => (
              <div key={item.label}>
                <div className="mb-1 flex justify-between text-xs">
                  <span className="text-slate-400">{item.label}</span>
                  <span className="font-medium tabular-nums text-slate-200">{item.count}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-white/[0.07]">
                  <div
                    className="h-full rounded-full bg-cyan-400"
                    style={{ width: events.length ? `${(item.count / events.length) * 100}%` : "0%" }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div>
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Evidence source availability
          </h5>
          <div className="mt-3 space-y-2">
            {sources.map((source) => (
              <div key={source.name} className="flex items-center justify-between gap-3 rounded-lg border border-white/[0.06] p-3">
                <div>
                  <p className="text-sm text-slate-200">{source.name}</p>
                  <p className="mt-1 text-xs text-slate-500">{source.detail}</p>
                </div>
                <span className={`text-xs font-semibold ${
                  source.status === "Available"
                    ? "text-emerald-300"
                    : source.status === "Unavailable"
                      ? "text-amber-300"
                      : "text-slate-400"
                }`}>
                  {source.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <div>
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Correlation analysis
          </h5>
          <p className="mt-2 text-2xl font-semibold tabular-nums text-white">{correlations.length}</p>
          <p className="mt-1 text-xs text-slate-500">Returned correlation relationships</p>
          {correlations.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {[...new Set(correlations.map((item) => item.correlation_type))].map((type) => (
                <span key={type} className="rounded-md bg-white/[0.06] px-2 py-1 text-xs text-slate-300">
                  {type.replaceAll("_", " ")}: {correlations.filter((item) => item.correlation_type === type).length}
                </span>
              ))}
            </div>
          )}
        </div>

        <div>
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Temporal analysis
          </h5>
          {temporal ? (
            <>
              <p className="mt-2 text-xs text-slate-400">
                Anomaly timestamp: {temporal.anomaly_timestamp
                  ? new Date(temporal.anomaly_timestamp).toLocaleString()
                  : "Not supplied"}
              </p>
              <div className="mt-3 grid grid-cols-2 gap-2">
                {temporalCounts.map((item) => (
                  <div key={item.label} className="rounded-lg bg-white/[0.04] p-2">
                    <p className="text-xs text-slate-500">{item.label}</p>
                    <p className="mt-1 text-lg font-semibold tabular-nums text-slate-200">{item.count}</p>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="mt-2 text-xs text-slate-500">
              No temporal analysis was returned for this investigation.
            </p>
          )}
        </div>
      </div>

      {unavailable.length > 0 && (
        <div className="mt-5 rounded-lg border border-amber-400/20 bg-amber-400/[0.04] p-3">
          <p className="text-xs font-semibold text-amber-200">Unavailable evidence sources</p>
          <p className="mt-1 text-xs text-slate-400">
            {unavailable.join(", ")}
          </p>
        </div>
      )}

      {(temporal?.limitations?.length ?? 0) > 0 && (
        <div className="mt-4">
          <p className="text-xs font-semibold text-slate-300">Temporal analysis limitations</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
            {temporal?.limitations?.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      <p className="mt-5 border-t border-white/[0.07] pt-4 text-xs leading-5 text-slate-500">
        Evidence availability and correlation describe retrieved data and relationships.
        They do not independently establish root cause or prove causation.
      </p>
    </section>
  );
}
function localDateTime(offsetMinutes = 0) {
  const date = new Date(Date.now() + offsetMinutes * 60_000);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}


function StatusBadge({ status }: { status: JobStatus }) {
  const styles: Record<JobStatus, string> = {
    QUEUED: "border-amber-400/20 bg-amber-400/10 text-amber-300",
    RUNNING: "border-cyan-400/20 bg-cyan-400/10 text-cyan-300",
    COMPLETED: "border-emerald-400/20 bg-emerald-400/10 text-emerald-300",
    FAILED: "border-rose-400/20 bg-rose-400/10 text-rose-300",
  };

  return (
    <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${styles[status]}`}>
      {status}
    </span>
  );
}

export default function IncidentsPage() {
  const [serviceName, setServiceName] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");
  const [backendConnected, setBackendConnected] = useState(false);
  const [databaseStatus, setDatabaseStatus] = useState("Unknown");
  const [neo4jConnected, setNeo4jConnected] = useState(false);

  useEffect(() => {
    setStartTime(localDateTime(-15));
    setEndTime(localDateTime());
  }, []);

  const refreshConnections = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/dashboard/overview`, {
        cache: "no-store",
      });
      if (!response.ok) throw new Error("Backend unavailable");
      const data = (await response.json()) as Overview;
      setBackendConnected(true);
      setDatabaseStatus(data.database_status ?? "Unknown");
    } catch {
      setBackendConnected(false);
      setDatabaseStatus("Unknown");
    }

    try {
      const response = await fetch(`${API_BASE}/dashboard/topology`, {
        cache: "no-store",
      });
      setNeo4jConnected(response.ok);
    } catch {
      setNeo4jConnected(false);
    }
  }, []);

  useEffect(() => {
    void refreshConnections();
  }, [refreshConnections]);

  const submitIncident = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError("");
    setJob(null);

    if (!serviceName.trim()) {
      setFormError("Enter a service name.");
      return;
    }

    const start = new Date(startTime);
    const end = new Date(endTime);

    if (
      Number.isNaN(start.getTime()) ||
      Number.isNaN(end.getTime()) ||
      start >= end
    ) {
      setFormError("The investigation start time must be earlier than the end time.");
      return;
    }

    setSubmitting(true);

    try {
      const response = await fetch(`${API_BASE}/rca/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          service_name: serviceName.trim(),
          start_time: start.toISOString(),
          end_time: end.toISOString(),
        }),
      });

      const body = await response.json().catch(() => null);

      if (!response.ok) {
        const detail =
          typeof body?.detail === "string"
            ? body.detail
            : `RCA submission failed (${response.status}).`;
        throw new Error(detail);
      }

      if (!isSubmission(body)) {
        throw new Error("RCA API returned an invalid submission response.");
      }

      const submission = body;

      setJob({
        job_id: submission.job_id,
        incident_id: submission.incident_id,
        status: submission.status,
        result: null,
        error: null,
      });
    } catch (error) {
      setFormError(
        error instanceof Error ? error.message : "Unable to submit the RCA investigation.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  useEffect(() => {
    if (!job?.job_id || !["QUEUED", "RUNNING"].includes(job.status)) {
      return;
    }

    let active = true;
    let timer: number | undefined;
    let controller: AbortController | null = null;

    const poll = async () => {
      controller = new AbortController();

      try {
        const response = await fetch(
          `${API_BASE}/rca/jobs/${encodeURIComponent(job.job_id)}`,
          {
            cache: "no-store",
            signal: controller.signal,
          },
        );

        const body = await response.json().catch(() => null);

        if (!response.ok) {
          throw new Error(
            typeof body?.detail === "string"
              ? body.detail
              : `Unable to retrieve job status (${response.status}).`,
          );
        }

        if (!isJobStatus(body)) {
          throw new Error("RCA API returned an invalid job-status response.");
        }

        if (active) setJob(body);
      } catch (error) {
        if (
          active &&
          !(error instanceof Error && error.name === "AbortError")
        ) {
          setJob((current) =>
            current
              ? {
                  ...current,
                  error:
                    error instanceof Error
                      ? error.message
                      : "Unable to retrieve job status.",
                }
              : current,
          );
        }
      } finally {
        if (active) {
          timer = window.setTimeout(() => void poll(), 2000);
        }
      }
    };

    void poll();

    return () => {
      active = false;

      if (timer !== undefined) {
        window.clearTimeout(timer);
      }

      controller?.abort();
    };
  }, [job?.job_id, job?.status]);

  const result = job?.result;
  const analysis = result?.root_cause_analysis;
  const candidates = analysis?.candidates ?? [];

  return (
    <AppShell
      backendConnected={backendConnected}
      databaseStatus={databaseStatus}
      neo4jConnected={neo4jConnected}
      onRefresh={() => void refreshConnections()}
    >
      <div className="mx-auto max-w-7xl space-y-7 px-6 py-8 lg:px-10">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-cyan-400">
              Root Cause Analysis
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-white">
              Incident investigations
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">
              Submit an incident window and investigate evidence-backed root-cause hypotheses.
            </p>
          </div>
          <div className="rounded-xl border border-white/[0.08] bg-white/[0.025] px-4 py-3">
            <p className="text-xs text-slate-500">Investigation engine</p>
            <p className="mt-1 text-sm font-medium text-slate-200">
              Asynchronous RCA
            </p>
          </div>
        </header>

        <section className="panel rounded-2xl p-6">
          <div className="mb-6">
            <h2 className="text-lg font-semibold text-white">Create investigation</h2>
            <p className="mt-1 text-sm text-slate-400">
              Specify the affected service and the timezone-aware investigation window.
            </p>
          </div>

          <form onSubmit={submitIncident} className="space-y-5">
            <div>
              <label htmlFor="service-name" className="mb-2 block text-sm font-medium text-slate-300">
                Affected service
              </label>
              <input
                id="service-name"
                name="service_name"
                value={serviceName}
                onChange={(event) => setServiceName(event.target.value)}
                placeholder="e.g. order-service"
                maxLength={255}
                required
                className="w-full rounded-xl border border-white/10 bg-[#0b101a] px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 focus:border-cyan-400/50"
              />
              <p className="mt-2 text-xs text-slate-500">
                Enter the exact service name present in your telemetry.
              </p>
            </div>

            <div className="grid gap-5 md:grid-cols-2">
              <div>
                <label htmlFor="start-time" className="mb-2 block text-sm font-medium text-slate-300">
                  Investigation start
                </label>
                <input
                  id="start-time"
                  type="datetime-local"
                  value={startTime}
                  onChange={(event) => setStartTime(event.target.value)}
                  required
                  className="w-full rounded-xl border border-white/10 bg-[#0b101a] px-4 py-3 text-sm text-white outline-none focus:border-cyan-400/50"
                />
              </div>

              <div>
                <label htmlFor="end-time" className="mb-2 block text-sm font-medium text-slate-300">
                  Investigation end
                </label>
                <input
                  id="end-time"
                  type="datetime-local"
                  value={endTime}
                  onChange={(event) => setEndTime(event.target.value)}
                  required
                  className="w-full rounded-xl border border-white/10 bg-[#0b101a] px-4 py-3 text-sm text-white outline-none focus:border-cyan-400/50"
                />
              </div>
            </div>

            {formError && (
              <div role="alert" className="rounded-xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-300">
                {formError}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] pt-5">
              <p className="text-xs text-slate-500">
                The investigation runs through the existing RCA job worker.
              </p>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-xl border border-cyan-300/20 bg-cyan-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-cyan-300 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting ? "Submitting..." : "Run RCA investigation"}
              </button>
            </div>
          </form>
        </section>

        {job && (
          <section className="panel space-y-6 rounded-2xl p-6" aria-live="polite">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-xs uppercase tracking-[0.15em] text-slate-500">
                  Investigation status
                </p>
                <h2 className="mt-1 text-lg font-semibold text-white">
                  RCA job
                </h2>
              </div>
              <StatusBadge status={job.status} />
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-xl bg-white/[0.03] p-4">
                <p className="text-xs text-slate-500">Job ID</p>
                <p className="mt-2 break-all font-mono text-xs text-slate-300">
                  {job.job_id}
                </p>
              </div>
              <div className="rounded-xl bg-white/[0.03] p-4">
                <p className="text-xs text-slate-500">Incident ID</p>
                <p className="mt-2 break-all font-mono text-xs text-slate-300">
                  {job.incident_id}
                </p>
              </div>
            </div>

            {["QUEUED", "RUNNING"].includes(job.status) && (
              <div className="rounded-xl border border-cyan-400/15 bg-cyan-400/[0.05] p-4">
                <p className="text-sm font-medium text-cyan-200">
                  {job.status === "QUEUED"
                    ? "Your investigation is waiting for the RCA worker."
                    : "The RCA worker is processing your investigation."}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  Job status refreshes automatically every two seconds.
                </p>
              </div>
            )}

            {job.error && (
              <div role="alert" className="rounded-xl border border-rose-400/20 bg-rose-400/10 p-4 text-sm text-rose-300">
                {job.error}
              </div>
            )}

            {job.status === "FAILED" && (
              <div className="rounded-xl border border-rose-400/20 bg-rose-400/[0.05] p-4">
                <p className="text-sm font-semibold text-rose-300">Investigation failed</p>
                <p className="mt-2 text-sm text-slate-300">
                  {job.error ?? "The RCA worker did not complete this investigation."}
                </p>
              </div>
            )}

            {job.status === "COMPLETED" && result && analysis && (
              <div className="space-y-6 border-t border-white/[0.07] pt-6">
                <div>
                  <p className="text-xs uppercase tracking-[0.15em] text-emerald-400">
                    Analysis completed
                  </p>
                  <h3 className="mt-2 text-xl font-semibold text-white">
                    Root-cause findings
                  </h3>
                  <p className="mt-2 text-sm text-slate-400">
                    Investigation: {analysis.investigation_status.replaceAll("_", " ")}
                    {" ÃƒÆ’Ã¢â‚¬Å¡Ã‚Â· "}
                    Evidence: {analysis.evidence_status}
                  </p>
                </div>

                <EvidenceOverview evidence={result.evidence} />

                {candidates.length === 0 ? (
                  <div className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-5">
                    <p className="font-medium text-amber-200">
                      No root-cause candidates were identified.
                    </p>
                    <p className="mt-2 text-sm text-slate-400">
                      The available evidence was insufficient or no candidates were produced.
                      Review the investigation limitations and collect additional telemetry
                      before drawing a conclusion.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {candidates.map((candidate, index) => {
                      const explanation = result.explanations?.candidate_explanations
                        ?.find((item) => item.candidate_id === candidate.candidate_id);
                      const confidence = candidate.confidence_assessment;
                      const dimensions = [
                        ["Direct fault evidence", "direct_fault_evidence"],
                        ["Temporal relevance", "temporal_relevance"],
                        ["Topology relevance", "topology_relevance"],
                        ["Cross-source corroboration", "cross_source_corroboration"],
                        ["Evidence coverage", "evidence_coverage"],
                        ["Evidence consistency", "evidence_consistency"],
                      ] as const;

                      return (
                        <article
                          key={candidate.candidate_id}
                          className="rounded-xl border border-white/[0.08] bg-white/[0.025] p-5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div>
                              <p className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
                                Ranked candidate #{index + 1}
                              </p>
                              <h4 className="mt-1 text-base font-semibold text-white">
                                {candidate.service_name}
                              </h4>
                              <p className="mt-1 text-xs text-slate-500">
                                ID: {candidate.candidate_id}
                              </p>
                            </div>
                            <span className="rounded-lg bg-white/[0.06] px-3 py-2 text-sm font-semibold text-white">
                              {candidate.verification_status}
                            </span>
                          </div>

                          <div className="mt-5">
                            <div className="flex items-center justify-between gap-3 text-sm">
                              <span className="font-medium text-slate-300">
                                Heuristic ranking score
                              </span>
                              <span className="font-semibold tabular-nums text-white">
                                {candidate.ranking_score.toFixed(1)} / 100
                              </span>
                            </div>
                            <div
                              className="mt-2 h-2 overflow-hidden rounded-full bg-white/10"
                              role="progressbar"
                              aria-label={`Heuristic ranking score for ${candidate.service_name}`}
                              aria-valuemin={0}
                              aria-valuemax={100}
                              aria-valuenow={candidate.ranking_score}
                            >
                              <div
                                className="h-full rounded-full bg-cyan-400"
                                style={{
                                  width: `${Math.min(100, Math.max(0, candidate.ranking_score))}%`,
                                }}
                              />
                            </div>
                            <p className="mt-2 text-xs text-slate-500">
                              Diagnostic ranking only; this score is not a probability of causation.
                            </p>
                          </div>

                          <p className="mt-4 text-sm leading-6 text-slate-300">
                            {candidate.hypothesis}
                          </p>

                          {candidate.score_breakdown &&
                            Object.keys(candidate.score_breakdown).length > 0 && (
                              <div className="mt-5 rounded-lg border border-white/[0.07] p-4">
                                <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                                  Ranking score breakdown
                                </h5>
                                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                                  {Object.entries(candidate.score_breakdown).map(
                                    ([name, value]) => (
                                      <div
                                        key={name}
                                        className="flex items-center justify-between gap-3 text-xs"
                                      >
                                        <span className="text-slate-400">
                                          {name.replaceAll("_", " ")}
                                        </span>
                                        <span className="font-semibold tabular-nums text-slate-200">
                                          {value.toFixed(2)}
                                        </span>
                                      </div>
                                    ),
                                  )}
                                </div>
                              </div>
                            )}

                          {confidence ? (
                            <div className="mt-5 rounded-lg border border-cyan-400/15 bg-cyan-400/[0.035] p-4">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <h5 className="text-xs font-semibold uppercase tracking-wider text-cyan-200">
                                  Evidence confidence assessment
                                </h5>
                                <span className="text-sm font-semibold text-cyan-100">
                                  {confidence.confidence_score.toFixed(1)}% | {confidence.confidence_level}
                                </span>
                              </div>
                              <p className="mt-2 text-xs text-slate-400">
                                Measures the strength and quality of retrieved evidence,
                                not the probability that this service caused the incident.
                              </p>
                              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                                {dimensions.map(([label, key]) => {
                                  const value = confidence.evidence_quality?.[key];
                                  return (
                                    <div key={key}>
                                      <div className="mb-1 flex justify-between gap-2 text-xs">
                                        <span className="text-slate-400">{label}</span>
                                        <span className="tabular-nums text-slate-200">
                                          {typeof value === "number"
                                            ? `${value.toFixed(1)}%`
                                            : "Not assessed"}
                                        </span>
                                      </div>
                                      {typeof value === "number" && (
                                        <div className="h-1.5 overflow-hidden rounded-full bg-white/10">
                                          <div
                                            className="h-full rounded-full bg-cyan-400/80"
                                            style={{
                                              width: `${Math.min(100, Math.max(0, value))}%`,
                                            }}
                                          />
                                        </div>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                              {confidence.confidence_limitations.length > 0 && (
                                <div className="mt-4">
                                  <p className="text-xs font-semibold text-slate-300">
                                    Confidence limitations
                                  </p>
                                  <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
                                    {confidence.confidence_limitations.map((item, itemIndex) => (
                                      <li key={itemIndex}>{item}</li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                            </div>
                          ) : (
                            <p className="mt-4 text-xs text-slate-500">
                              No confidence assessment was supplied for this candidate.
                            </p>
                          )}

                          {explanation?.graph_context && (
                            <section className="mt-5 rounded-xl border border-cyan-400/20 bg-cyan-400/[0.03] p-4">
                              <div className="flex flex-wrap items-center justify-between gap-3">
                                <div>
                                  <h5 className="text-sm font-semibold text-cyan-200">
                                    Graph RAG - Service dependency context
                                  </h5>
                                  <p className="mt-1 text-xs text-slate-400">
                                    Structural relationships retrieved from the service topology.
                                  </p>
                                </div>
                                <span className={`rounded-full border px-3 py-1 text-[11px] font-semibold ${
                                  explanation.graph_context.topology_available
                                    ? "border-emerald-400/30 text-emerald-300"
                                    : "border-amber-400/30 text-amber-300"
                                }`}>
                                  {explanation.graph_context.topology_available
                                    ? "Topology available"
                                    : "Topology unavailable"}
                                </span>
                              </div>

                              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                                <div className="rounded-lg border border-white/[0.08] bg-black/20 p-3">
                                  <p className="text-[11px] uppercase tracking-wider text-slate-500">
                                    Incident service
                                  </p>
                                  <p className="mt-1 text-sm font-semibold text-slate-200">
                                    {explanation.graph_context.incident_service}
                                  </p>
                                </div>

                                <div className="rounded-lg border border-white/[0.08] bg-black/20 p-3">
                                  <p className="text-[11px] uppercase tracking-wider text-slate-500">
                                    Candidate relationship
                                  </p>
                                  <p className="mt-1 text-sm font-semibold text-slate-200">
                                    {explanation.graph_context.candidate_relationship.replaceAll("_", " ")}
                                  </p>
                                </div>
                              </div>

                              <div className="mt-4 rounded-lg border border-white/[0.08] p-3">
                                <h6 className="text-xs font-semibold text-slate-300">
                                  Candidate graph retrieval
                                </h6>

                                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                                  <span className="rounded bg-slate-800 px-2 py-1 text-slate-300">
                                    {explanation.graph_context.candidate_graph_evidence.status.replaceAll("_", " ")}
                                  </span>
                                  <span className="text-slate-500">
                                    {explanation.graph_context.candidate_graph_evidence.relationship.replaceAll("_", " ")}
                                  </span>
                                </div>

                                {explanation.graph_context.candidate_graph_evidence.path_services.length > 0 ? (
                                  <div className="mt-3">
                                    <p className="text-[11px] uppercase tracking-wider text-slate-500">
                                      Retrieved service path
                                    </p>
                                    <div className="mt-2 flex flex-wrap items-center gap-2">
                                      {explanation.graph_context.candidate_graph_evidence.path_services.map((service, index) => (
                                        <div key={`${service}-${index}`} className="flex items-center gap-2">
                                          <span className="rounded-md border border-cyan-400/20 bg-cyan-400/[0.06] px-3 py-2 text-xs font-medium text-cyan-100">
                                            {service}
                                          </span>
                                          {index < explanation.graph_context.candidate_graph_evidence.path_services.length - 1 && (
                                            <span className="text-slate-500" aria-label="connected to">
                                              â†’
                                            </span>
                                          )}
                                        </div>
                                      ))}
                                    </div>
                                  </div>
                                ) : (
                                  <p className="mt-3 text-xs text-slate-500">
                                    No service path was returned by graph retrieval.
                                  </p>
                                )}

                                {explanation.graph_context.candidate_graph_evidence.path_edges.length > 0 && (
                                  <div className="mt-4 space-y-2">
                                    <p className="text-[11px] uppercase tracking-wider text-slate-500">
                                      Dependency edges
                                    </p>
                                    {explanation.graph_context.candidate_graph_evidence.path_edges.map((edge, index) => (
                                      <div
                                        key={`${edge.source_service}-${edge.target_service}-${index}`}
                                        className="rounded-md bg-black/20 p-3 text-xs"
                                      >
                                        <p className="font-medium text-slate-200">
                                          {edge.source_service}
                                          <span className="mx-2 text-cyan-300">depends on</span>
                                          {edge.target_service}
                                        </p>
                                        <p className="mt-1 text-[11px] text-slate-500">
                                          Traversal: {edge.traversal.replaceAll("_", " ").toLowerCase()}
                                        </p>
                                      </div>
                                    ))}
                                  </div>
                                )}
                              </div>

                              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                                <div className="rounded-lg border border-white/[0.08] p-3">
                                  <h6 className="text-xs font-semibold text-slate-300">
                                    Upstream dependencies
                                  </h6>
                                  {explanation.graph_context.upstream_dependencies.length > 0 ? (
                                    <ul className="mt-2 space-y-1 text-xs text-slate-400">
                                      {explanation.graph_context.upstream_dependencies.map((service) => (
                                        <li key={service}>{service}</li>
                                      ))}
                                    </ul>
                                  ) : (
                                    <p className="mt-2 text-xs text-slate-500">None returned</p>
                                  )}
                                </div>

                                <div className="rounded-lg border border-white/[0.08] p-3">
                                  <h6 className="text-xs font-semibold text-slate-300">
                                    Downstream impact
                                  </h6>
                                  {explanation.graph_context.downstream_impact.length > 0 ? (
                                    <ul className="mt-2 space-y-1 text-xs text-slate-400">
                                      {explanation.graph_context.downstream_impact.map((service) => (
                                        <li key={service}>{service}</li>
                                      ))}
                                    </ul>
                                  ) : (
                                    <p className="mt-2 text-xs text-slate-500">None returned</p>
                                  )}
                                </div>
                              </div>

                              <div className="mt-4 rounded-lg border border-cyan-400/10 bg-black/20 p-3">
                                <h6 className="text-xs font-semibold text-cyan-200">
                                  Graph interpretation
                                </h6>
                                <p className="mt-2 text-xs leading-5 text-slate-300">
                                  {explanation.graph_context.interpretation}
                                </p>
                              </div>

                              <p className="mt-3 text-[11px] leading-5 text-amber-300/90">
                                A dependency path describes structural relationships between services.
                                It does not independently establish that a service caused the incident.
                              </p>
                            </section>
                          )}
                          <div className="mt-5 grid gap-4 sm:grid-cols-2">
                            <div className="rounded-lg border border-emerald-400/15 p-4">
                              <h5 className="text-xs font-semibold uppercase tracking-wider text-emerald-300">
                                Supporting evidence
                              </h5>
                              <p className="mt-2 text-xs text-slate-400">
                                Evidence IDs: {candidate.supporting_evidence_ids.length
                                  ? candidate.supporting_evidence_ids.join(", ")
                                  : "None supplied"}
                              </p>
                              {explanation?.supporting_evidence?.map((item) => (
                                <article
                                  key={String(item.evidence_id)}
                                  className="mt-3 rounded-lg border border-emerald-400/10 bg-black/20 p-3"
                                >
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="text-xs font-semibold text-emerald-200">
                                      Evidence #{item.evidence_id}
                                    </span>
                                    <span className="rounded bg-slate-800 px-2 py-1 text-[10px] uppercase text-slate-300">
                                      {item.event_type}
                                    </span>
                                  </div>

                                  <p className="mt-2 text-xs font-medium text-slate-200">
                                    {item.service_name}
                                    {item.operation_name ? ` / ${item.operation_name}` : ""}
                                  </p>

                                  <p className="mt-1 text-[11px] text-slate-500">
                                    {new Date(item.timestamp).toLocaleString()}
                                  </p>

                                  {item.status && (
                                    <p className="mt-2 text-xs text-slate-300">
                                      Status: {item.status}
                                    </p>
                                  )}

                                  {item.message && (
                                    <p className="mt-2 whitespace-pre-wrap break-words text-xs leading-5 text-slate-400">
                                      {item.message}
                                    </p>
                                  )}

                                  {item.metric_name && (
                                    <p className="mt-2 text-xs text-slate-300">
                                      Metric: {item.metric_name}
                                      {item.metric_value !== null ? ` = ${item.metric_value}` : ""}
                                    </p>
                                  )}

                                  {item.trace_id && (
                                    <p className="mt-2 break-all text-[10px] text-slate-500">
                                      Trace ID: {item.trace_id}
                                    </p>
                                  )}
                                </article>
                              ))}
                              {explanation?.unresolved_supporting_evidence_ids?.map((id) => (
                                <p key={id} className="mt-2 text-xs text-amber-300">
                                  Unresolved evidence ID: {id}
                                </p>
                              ))}
                            </div>

                            <div className="rounded-lg border border-rose-400/15 p-4">
                              <h5 className="text-xs font-semibold uppercase tracking-wider text-rose-300">
                                Contradictory evidence
                              </h5>
                              <p className="mt-2 text-xs text-slate-400">
                                Evidence IDs: {candidate.contradictory_evidence_ids.length
                                  ? candidate.contradictory_evidence_ids.join(", ")
                                  : "None supplied"}
                              </p>
                              {explanation?.contradictory_evidence?.map((item) => (
                                <article
                                  key={String(item.evidence_id)}
                                  className="mt-3 rounded-lg border border-rose-400/10 bg-black/20 p-3"
                                >
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="text-xs font-semibold text-rose-200">
                                      Evidence #{item.evidence_id}
                                    </span>
                                    <span className="rounded bg-slate-800 px-2 py-1 text-[10px] uppercase text-slate-300">
                                      {item.event_type}
                                    </span>
                                  </div>

                                  <p className="mt-2 text-xs font-medium text-slate-200">
                                    {item.service_name}
                                    {item.operation_name ? ` / ${item.operation_name}` : ""}
                                  </p>

                                  <p className="mt-1 text-[11px] text-slate-500">
                                    {new Date(item.timestamp).toLocaleString()}
                                  </p>

                                  {item.status && (
                                    <p className="mt-2 text-xs text-slate-300">
                                      Status: {item.status}
                                    </p>
                                  )}

                                  {item.message && (
                                    <p className="mt-2 whitespace-pre-wrap break-words text-xs leading-5 text-slate-400">
                                      {item.message}
                                    </p>
                                  )}

                                  {item.metric_name && (
                                    <p className="mt-2 text-xs text-slate-300">
                                      Metric: {item.metric_name}
                                      {item.metric_value !== null ? ` = ${item.metric_value}` : ""}
                                    </p>
                                  )}

                                  {item.trace_id && (
                                    <p className="mt-2 break-all text-[10px] text-slate-500">
                                      Trace ID: {item.trace_id}
                                    </p>
                                  )}
                                </article>
                              ))}
                              {explanation?.unresolved_contradictory_evidence_ids?.map((id) => (
                                <p key={id} className="mt-2 text-xs text-amber-300">
                                  Unresolved evidence ID: {id}
                                </p>
                              ))}
                            </div>
                          </div>

                          {explanation?.temporal_context && explanation.temporal_context.length > 0 && (
                            <section className="mt-5 rounded-xl border border-violet-400/15 p-4">
                              <h5 className="text-sm font-semibold text-violet-200">
                                Temporal evidence context
                              </h5>
                              <p className="mt-1 text-xs text-slate-500">
                                Evidence positions relative to the detected anomaly.
                              </p>

                              <div className="mt-3 space-y-2">
                                {explanation.temporal_context.map((item, index) => (
                                  <div
                                    key={`${item.evidence_id}-${index}`}
                                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-black/20 p-3"
                                  >
                                    <div>
                                      <p className="text-xs font-medium text-slate-200">
                                        Evidence #{item.evidence_id}
                                      </p>
                                      <span className={`mt-1 inline-block rounded px-2 py-1 text-[10px] font-semibold ${
                                        item.position === "BEFORE"
                                          ? "bg-sky-400/10 text-sky-300"
                                          : item.position === "AT"
                                            ? "bg-amber-400/10 text-amber-300"
                                            : item.position === "AFTER"
                                              ? "bg-violet-400/10 text-violet-300"
                                              : "bg-slate-700 text-slate-300"
                                      }`}>
                                        {item.position}
                                      </span>
                                    </div>

                                    <p className="text-xs tabular-nums text-slate-400">
                                      {item.seconds_from_anomaly !== null
                                        ? `${item.seconds_from_anomaly.toFixed(2)} seconds from anomaly`
                                        : "Time offset unavailable"}
                                    </p>
                                  </div>
                                ))}
                              </div>
                            </section>
                          )}
                          {explanation?.ranking_reasons && explanation.ranking_reasons.length > 0 && (
                            <div className="mt-4">
                              <h5 className="text-xs font-semibold text-slate-300">
                                Ranking explanation
                              </h5>
                              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
                                {explanation.ranking_reasons.map((reason) => (
                                  <li key={reason.factor} className="flex flex-wrap justify-between gap-2">
                                    <span>
                                      {reason.label}
                                      <span className="ml-2 text-slate-500">
                                        ({reason.factor.replaceAll("_", " ")})
                                      </span>
                                    </span>
                                    <span className="font-medium tabular-nums text-slate-200">
                                      {reason.component_score.toFixed(2)}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}

                          {explanation?.interpretation && (
                            <div className="mt-4 rounded-lg border border-cyan-400/15 bg-cyan-400/[0.035] p-4">
                              <h5 className="text-xs font-semibold text-cyan-200">
                                Candidate interpretation
                              </h5>
                              <p className="mt-2 text-xs leading-5 text-slate-300">
                                {explanation.interpretation}
                              </p>
                            </div>
                          )}
                          {(candidate.limitations.length > 0 ||
                            (explanation?.limitations?.length ?? 0) > 0) && (
                            <div className="mt-4 rounded-lg border border-amber-400/15 p-4">
                              <h5 className="text-xs font-semibold text-amber-200">
                                Candidate limitations
                              </h5>
                              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
                                {[
                                  ...candidate.limitations,
                                  ...(explanation?.limitations ?? []),
                                ]
                                  .filter((item, itemIndex, items) => items.indexOf(item) === itemIndex)
                                  .map((item, itemIndex) => (
                                    <li key={itemIndex}>{item}</li>
                                  ))}
                              </ul>
                            </div>
                          )}
                        </article>
                      );
                    })}
                  </div>
                )}

                {analysis.limitations.length > 0 && (
                  <div className="rounded-xl border border-white/[0.08] p-4">
                    <h4 className="text-sm font-semibold text-slate-200">
                      Investigation limitations
                    </h4>
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
                      {analysis.limitations.map((item, index) => (
                        <li key={index}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <p className="text-xs leading-5 text-slate-500">
                  {result.disclaimer ??
                    "Root-cause candidates are evidence-backed hypotheses, not proof of causation. Review the available evidence and limitations before taking action."}
                </p>
              </div>
            )}
          </section>
        )}

        <p className="text-center text-xs text-slate-600">
          TraceRCA AI ÃƒÆ’Ã¢â‚¬Å¡Ã‚Â· Incident investigation workspace
        </p>
      </div>
    </AppShell>
  );
}

