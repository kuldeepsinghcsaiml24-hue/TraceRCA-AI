"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import RecoveryAudit from "./recovery-audit";
import type { FormEvent, ReactNode } from "react";
import AppShell from "@/components/layout/app-shell";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

type JsonRecord = Record<string, unknown>;

type Overview = {
  database_status?: string;
};

type Recommendation = JsonRecord & {
  recommendation_id?: string;
  action?: string;
  target_service?: string;
  rationale?: string;
  description?: string;
};

type PolicyResult = JsonRecord & {
  recommendation_id?: string;
  decision?: string;
  reason?: string;
  reasons?: string[];
};

type RCAResponse = JsonRecord & {
  incident_id?: string;
  remediation_plan?: {
    plan?: {
      recommendations?: Recommendation[];
      evidence_status?: string;
    };
  };
  policy_validation?: {
    validation_status?: string;
    policy_version?: string;
    recommendation_results?: PolicyResult[];
  };
  root_cause_analysis?: JsonRecord;
  evidence?: JsonRecord;
  disclaimer?: string;
};

function asRecord(value: unknown): JsonRecord {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonRecord)
    : {};
}

function pretty(value: unknown): string {
  if (value === null || value === undefined) return "Not provided";
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2);
}

function label(value: unknown): string {
  if (typeof value !== "string" || !value.trim()) return "Not provided";
  return value.replaceAll("_", " ");
}

function statusTone(value: unknown): string {
  const normalized = String(value ?? "").toUpperCase();
  if (["ELIGIBLE_FOR_APPROVAL", "VALIDATED", "PASS", "APPROVED"].includes(normalized))
    return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  if (["BLOCKED", "REJECTED", "FAILED", "INVALID"].includes(normalized))
    return "border-rose-500/30 bg-rose-500/10 text-rose-300";
  return "border-amber-500/30 bg-amber-500/10 text-amber-200";
}

function Panel({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-white/[0.08] bg-[#0d121d] p-5 shadow-xl shadow-black/10">
      <div className="mb-4">
        <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
        {description && <p className="mt-1 text-xs text-slate-500">{description}</p>}
      </div>
      {children}
    </section>
  );
}

export default function RemediationPage() {
  const [backendConnected, setBackendConnected] = useState(false);
  const [databaseStatus, setDatabaseStatus] = useState("Unknown");
  const [serviceName, setServiceName] = useState("payment-service");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [loading, setLoading] = useState(false);
  const [pageLoading, setPageLoading] = useState(true);
  const [error, setError] = useState("");
  const [result, setResult] = useState<RCAResponse | null>(null);

  const refreshStatus = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/dashboard/overview`, {
        cache: "no-store",
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = (await response.json()) as Overview;
      setDatabaseStatus(data.database_status ?? "Unknown");
      setBackendConnected(true);
    } catch {
      setBackendConnected(false);
      setDatabaseStatus("Unavailable");
    } finally {
      setPageLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    const loadInitialStatus = async () => {
      try {
        const response = await fetch(`${API_BASE}/dashboard/overview`, {
          cache: "no-store",
        });

        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }

        const data = (await response.json()) as Overview;

        if (cancelled) return;

        setDatabaseStatus(data.database_status ?? "Unknown");
        setBackendConnected(true);
      } catch {
        if (cancelled) return;

        setBackendConnected(false);
        setDatabaseStatus("Unavailable");
      } finally {
        if (!cancelled) {
          setPageLoading(false);
        }
      }
    };

    void loadInitialStatus();

    return () => {
      cancelled = true;
    };
  }, []);

  const recommendations = useMemo(
    () => result?.remediation_plan?.plan?.recommendations ?? [],
    [result]
  );
  const policyResults = useMemo(
    () => result?.policy_validation?.recommendation_results ?? [],
    [result]
  );

  const runAnalysis = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setResult(null);

    if (!serviceName.trim() || !startTime || !endTime) {
      setError("Provide a service name, start time and end time.");
      return;
    }

    const start = new Date(startTime);
    const end = new Date(endTime);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || start >= end) {
      setError("The investigation start time must be earlier than the end time.");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/rca/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          service_name: serviceName.trim(),
          start_time: start.toISOString(),
          end_time: end.toISOString(),
        }),
      });

      const payload: unknown = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = asRecord(payload).detail;
        throw new Error(
          typeof detail === "string" ? detail : `RCA request failed (HTTP ${response.status})`
        );
      }

      const data = asRecord(payload) as RCAResponse;
      setResult(data);
      await refreshStatus();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to run RCA.");
    } finally {
      setLoading(false);
    }
  };

  const refreshAll = () => {
    void refreshStatus();
  };

  const rootCause = asRecord(result?.root_cause_analysis);
  const evidence = asRecord(result?.evidence);

  return (
    <AppShell
      backendConnected={backendConnected}
      databaseStatus={databaseStatus}
      neo4jConnected={false}
      onRefresh={refreshAll}
    >
      <div className="mx-auto max-w-7xl space-y-6 px-5 py-8 lg:px-8">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-cyan-400">
              Part 3 Â· Auto-Healing
            </p>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
              Remediation Center
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">
              Generate remediation recommendations from a real RCA investigation
              and inspect the backend policy-safety decisions.
            </p>
          </div>
          <div className="rounded-xl border border-amber-500/20 bg-amber-500/[0.06] px-4 py-3 text-xs text-amber-200">
            Advisory workflow Â· Execution remains authorization-protected
          </div>
        </header>

        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-white/[0.08] bg-[#0d121d] p-4">
            <p className="text-xs text-slate-500">Backend connection</p>
            <p className={`mt-2 text-lg font-semibold ${backendConnected ? "text-emerald-300" : "text-rose-300"}`}>
              {pageLoading ? "Checkingâ€¦" : backendConnected ? "Connected" : "Unavailable"}
            </p>
          </div>
          <div className="rounded-xl border border-white/[0.08] bg-[#0d121d] p-4">
            <p className="text-xs text-slate-500">Database status</p>
            <p className="mt-2 text-lg font-semibold text-slate-100">{databaseStatus}</p>
          </div>
          <div className="rounded-xl border border-white/[0.08] bg-[#0d121d] p-4">
            <p className="text-xs text-slate-500">Current investigation</p>
            <p className="mt-2 truncate text-sm font-semibold text-slate-100">
              {result?.incident_id ?? "No RCA run yet"}
            </p>
          </div>
        </div>

        <Panel
          title="Run root-cause analysis"
          description="Uses the existing FastAPI /rca/analyze endpoint. Recommendations and policy decisions come from its response."
        >
          <form onSubmit={runAnalysis} className="grid gap-4 md:grid-cols-2">
            <label className="text-xs text-slate-400">
              Target service
              <input
                value={serviceName}
                onChange={(event) => setServiceName(event.target.value)}
                className="mt-2 w-full rounded-lg border border-white/10 bg-[#080d17] px-3 py-2.5 text-sm text-white outline-none focus:border-cyan-500/60"
                placeholder="payment-service"
                required
              />
            </label>
            <div className="hidden md:block" />
            <label className="text-xs text-slate-400">
              Investigation start
              <input
                type="datetime-local"
                value={startTime}
                onChange={(event) => setStartTime(event.target.value)}
                className="mt-2 w-full rounded-lg border border-white/10 bg-[#080d17] px-3 py-2.5 text-sm text-white outline-none focus:border-cyan-500/60"
                required
              />
            </label>
            <label className="text-xs text-slate-400">
              Investigation end
              <input
                type="datetime-local"
                value={endTime}
                onChange={(event) => setEndTime(event.target.value)}
                className="mt-2 w-full rounded-lg border border-white/10 bg-[#080d17] px-3 py-2.5 text-sm text-white outline-none focus:border-cyan-500/60"
                required
              />
            </label>
            <div className="flex flex-wrap items-center gap-3 md:col-span-2">
              <button
                type="submit"
                disabled={loading || !backendConnected}
                className="rounded-lg bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? "Analyzingâ€¦" : "Run RCA + Generate Remediation"}
              </button>
              <span className="text-xs text-slate-500">
                Select a time window containing telemetry for the target service.
              </span>
            </div>
          </form>
          {error && (
            <div role="alert" className="mt-4 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">
              {error}
            </div>
          )}
        </Panel>
        {result && (
  <Panel
    title="Ollama AI Healing Reasoning"
    description="Local LLM advisory proposals with policy safeguards."
  >
    <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-black/30 p-4 text-xs text-slate-300">
      {pretty(result.ollama_advisory)}
    </pre>
  </Panel>
)}

<RecoveryAudit />

        {result && (
          <>
            <div className="grid gap-6 lg:grid-cols-2">
              <Panel title="Remediation plan" description="Structured recommendations returned by the backend P3.1 engine.">
                <div className="mb-4 flex flex-wrap gap-2 text-xs">
                  <span className="rounded-full border border-white/10 px-3 py-1 text-slate-300">
                    Incident: {result.incident_id ?? "Unknown"}
                  </span>
                  <span className="rounded-full border border-white/10 px-3 py-1 text-slate-300">
                    Evidence: {label(result.remediation_plan?.plan?.evidence_status)}
                  </span>
                </div>
                {recommendations.length === 0 ? (
                  <p className="text-sm text-slate-500">The backend returned no remediation recommendations for this RCA result.</p>
                ) : (
                  <div className="space-y-3">
                    {recommendations.map((item, index) => (
                      <article key={String(item.recommendation_id ?? index)} className="rounded-xl border border-white/[0.08] bg-[#080d17] p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="text-sm font-semibold text-white">
                            {label(item.action ?? item.description ?? `Recommendation ${index + 1}`)}
                          </p>
                          <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[10px] font-semibold text-amber-200">
                            {label(item.execution_status ?? "NOT_EXECUTED")}
                          </span>
                        </div>
                        <p className="mt-2 text-xs text-slate-400">
                          Target: {label(item.target_service)}
                        </p>
                        <p className="mt-2 text-xs leading-5 text-slate-400">
                          {String(item.rationale ?? item.reason ?? item.description ?? "The backend did not provide a separate rationale field.")}
                        </p>
                        <details className="mt-3">
                          <summary className="cursor-pointer text-xs text-cyan-300">View recommendation payload</summary>
                          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words rounded-lg bg-black/30 p-3 text-[11px] text-slate-400">{pretty(item)}</pre>
                        </details>
                      </article>
                    ))}
                  </div>
                )}
              </Panel>

              <Panel title="Policy and safety validation" description="P3.2 policy evaluator decisions. Eligibility is not execution authorization.">
                <div className="mb-4 flex flex-wrap items-center gap-2">
                  <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${statusTone(result.policy_validation?.validation_status)}`}>
                    {label(result.policy_validation?.validation_status)}
                  </span>
                  <span className="text-xs text-slate-500">
                    Policy version: {String(result.policy_validation?.policy_version ?? "Not provided")}
                  </span>
                </div>
                {policyResults.length === 0 ? (
                  <p className="text-sm text-slate-500">No per-recommendation policy results were returned.</p>
                ) : (
                  <div className="space-y-3">
                    {policyResults.map((item, index) => (
                      <article key={String(item.recommendation_id ?? index)} className="rounded-xl border border-white/[0.08] bg-[#080d17] p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="text-xs text-slate-300">
                            {String(item.recommendation_id ?? `Policy result ${index + 1}`)}
                          </p>
                          <span className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold ${statusTone(item.decision)}`}>
                            {label(item.decision)}
                          </span>
                        </div>
                        <p className="mt-2 text-xs text-slate-400">
                          {String(item.reason ?? (Array.isArray(item.reasons) ? item.reasons.join("; ") : "See full policy result for validation details."))}
                        </p>
                        <p className="mt-2 text-[11px] text-slate-500">
                          Human approval required: {String(item.human_approval_required ?? "Not specified")} Â·
                          Execution authorized: {String(item.execution_authorized ?? "Not specified")} Â·
                          Execution status: {label(item.execution_status)}
                        </p>
                      </article>
                    ))}
                  </div>
                )}
              </Panel>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Panel title="Root-cause analysis" description="Original RCA output associated with this remediation plan.">
                <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-black/30 p-3 text-[11px] leading-5 text-slate-400">{pretty(rootCause)}</pre>
              </Panel>
              <Panel title="Evidence and explanation" description="Evidence object returned by the same RCA request.">
                <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-black/30 p-3 text-[11px] leading-5 text-slate-400">{pretty(evidence)}</pre>
              </Panel>
            </div>

            {result.disclaimer && (
              <p className="text-xs leading-5 text-slate-500">{result.disclaimer}</p>
            )}
          </>
        )}

        {!result && (
          <Panel title="Remediation lifecycle" description="The dashboard will populate the first two stages from the live RCA response.">
            <div className="grid gap-3 sm:grid-cols-4">
              {[
                ["01", "RCA analysis", "Live endpoint"],
                ["02", "Recommendation", "P3.1"],
                ["03", "Safety validation", "P3.2"],
                ["04", "Approval / execution", "Protected"],
              ].map(([number, title, detail]) => (
                <div key={number} className="rounded-xl border border-white/[0.08] bg-[#080d17] p-4">
                  <p className="text-xs text-cyan-400">{number}</p>
                  <p className="mt-2 text-sm font-semibold text-slate-200">{title}</p>
                  <p className="mt-1 text-xs text-slate-500">{detail}</p>
                </div>
              ))}
            </div>
            <p className="mt-4 text-xs leading-5 text-amber-200/80">
              Approval, controlled execution, health verification and rollback are not enabled from this page. The backend currently requires trusted authorization principals for those protected routes.
            </p>
          </Panel>
        )}

        <footer className="border-t border-white/[0.07] pt-4 text-xs text-slate-600">
          TraceRCA AI Â· Part 3 frontend integration Â· Data is loaded from the live FastAPI backend.
        </footer>
      </div>
    </AppShell>
  );
}

