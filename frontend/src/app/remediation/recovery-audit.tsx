
"use client";

import { useState } from "react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://127.0.0.1:8000";

type RecordData = Record<string, unknown>;

export default function RecoveryAudit() {
  const [token, setToken] = useState("");
  const [executionId, setExecutionId] = useState("");
  const [verificationId, setVerificationId] = useState("");

  const [approval, setApproval] =
    useState<RecordData | null>(null);

  const [execution, setExecution] =
    useState<RecordData | null>(null);

  const [verification, setVerification] =
    useState<RecordData | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadAudit = async () => {
    setLoading(true);
    setError("");
    setApproval(null);
    setExecution(null);
    setVerification(null);

    try {
      const headers = {
        Authorization: `Bearer ${token.trim()}`,
      };

      const read = async (path: string) => {
        const response = await fetch(`${API_BASE}${path}`, {
          headers,
          cache: "no-store",
          redirect: "error",
        });

        if (!response.ok) {
          throw new Error(`Request failed: HTTP ${response.status}`);
        }

        return (await response.json()) as RecordData;
      };

      const executionData = await read(
        `/remediation/executions/${encodeURIComponent(executionId.trim())}`
      );

      const approvalData = await read(
        `/remediation/approvals/${encodeURIComponent(
          String(executionData.approval_id)
        )}`
      );

      let verificationData = null;

      if (verificationId.trim()) {
        verificationData = await read(
          `/remediation/health-verifications/${encodeURIComponent(
            verificationId.trim()
          )}`
        );

        if (
          verificationData.execution_id !==
          executionData.execution_id
        ) {
          throw new Error(
            "Verification does not match this execution."
          );
        }
      }

      setExecution(executionData);
      setApproval(approvalData);
      setVerification(verificationData);

    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Unable to load recovery audit."
      );
    } finally {
      setLoading(false);
    }
  };

  const statusColor = (status: unknown) => {
    if (["APPROVED", "SUCCEEDED", "HEALTHY"].includes(String(status))) {
      return "text-emerald-400";
    }

    if (["FAILED", "UNHEALTHY", "REJECTED"].includes(String(status))) {
      return "text-rose-400";
    }

    return "text-amber-400";
  };

  const fieldClass =
    "w-full rounded-lg border border-white/10 bg-[#080d17] px-3 py-3 text-sm text-white outline-none focus:border-cyan-500";

  return (
    <section className="space-y-5 rounded-2xl border border-white/10 bg-[#0d121d] p-5">

      <div>
        <h2 className="text-lg font-semibold text-white">
          Recovery Execution & Audit
        </h2>
        <p className="mt-1 text-xs text-slate-400">
          Live authenticated recovery records from TraceRCA backend.
        </p>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        <input
          type="password"
          autoComplete="off"
          placeholder="Local operator token"
          aria-label="Local operator token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          className={fieldClass}
        />

        <input
          placeholder="Execution ID"
          aria-label="Execution ID"
          value={executionId}
          onChange={(e) => setExecutionId(e.target.value)}
          className={fieldClass}
        />

        <input
          placeholder="Verification ID (optional)"
          aria-label="Verification ID"
          value={verificationId}
          onChange={(e) => setVerificationId(e.target.value)}
          className={fieldClass}
        />
      </div>

      <button
        type="button"
        disabled={loading || !token.trim() || !executionId.trim()}
        onClick={loadAudit}
        className="rounded-lg bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 disabled:opacity-50"
      >
        {loading ? "Loading..." : "Load Recovery Audit"}
      </button>

      {error && (
        <p role="alert" className="text-sm text-rose-400">{error}</p>
      )}

      <div className="grid gap-4 md:grid-cols-3">

        {[
          ["Human Approval", approval],
          ["Recovery Execution", execution],
          ["Health Verification", verification],
        ].map(([name, data]) => {
          const record = data as RecordData | null;

          return (
            <div
              key={String(name)}
              className="rounded-xl border border-white/10 bg-[#080d17] p-4"
            >
              <p className="text-xs text-slate-400">
                {String(name)}
              </p>

              <p className={`mt-3 text-xl font-bold ${statusColor(record?.status)}`}>
                {String(record?.status ?? "NOT LOADED")}
              </p>
            </div>
          );
        })}

      </div>

      {verification && (
        <div className="rounded-xl border border-white/10 p-4">
          <h3 className="mb-3 font-semibold text-white">
            Before / After Health Comparison
          </h3>

          <p className="mb-3 text-sm text-slate-400">
            Evidence: {String(verification.evidence_status)}
          </p>

          <pre className="overflow-auto whitespace-pre-wrap break-words text-xs text-slate-300">
            {JSON.stringify(
              verification.primary_comparisons,
              null,
              2
            )}
          </pre>
        </div>
      )}

      {execution && (
        <details className="rounded-xl border border-white/10 p-4">
          <summary className="cursor-pointer text-sm text-cyan-400">
            View complete audit records
          </summary>

          <pre className="mt-4 max-h-96 overflow-auto whitespace-pre-wrap break-words text-xs text-slate-400">
            {JSON.stringify(
              { approval, execution, verification },
              null,
              2
            )}
          </pre>
        </details>
      )}

    </section>
  );
}
