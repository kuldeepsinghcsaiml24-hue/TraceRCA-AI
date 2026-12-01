"use client";

import { usePathname } from "next/navigation";

interface TopbarProps {
  backendConnected: boolean;
  databaseConnected: boolean;
  onRefresh: () => void;
}

function StatusDot({ good }: { good: boolean }) {
  return (
    <span
      className={`inline-block h-2 w-2 rounded-full ${
        good ? "bg-emerald-400" : "bg-rose-400"
      }`}
      aria-hidden="true"
    />
  );
}

export default function Topbar({
  backendConnected,
  databaseConnected,
  onRefresh,
}: TopbarProps) {
  const pathname = usePathname();
  const systemConnected = backendConnected && databaseConnected;
  const pageTitle = pathname.startsWith("/incidents")
    ? "Incident investigations"
    : pathname.startsWith("/services")
      ? "Services & topology"
      : "Observability overview";

  return (
    <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-4 border-b border-white/[0.07] bg-[#080b12]/90 px-5 py-4 backdrop-blur-xl sm:px-8">
      <div>
        <p className="text-xs text-slate-500">
          TraceRCA AI / Workspace
        </p>
        <h2 className="mt-1 text-lg font-semibold text-white">
          {pageTitle}
        </h2>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div
          className="flex items-center gap-2 rounded-full border border-white/[0.08] px-3 py-2 text-xs"
          role="status"
          aria-live="polite"
        >
          <StatusDot good={systemConnected} />
          <span className="text-slate-300">
            {systemConnected ? "System connected" : "Connection issue"}
          </span>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          className="rounded-lg border border-white/[0.12] bg-white/[0.04] px-4 py-2 text-xs font-medium text-slate-200 transition hover:bg-white/[0.08]"
        >
          Refresh
        </button>
      </div>
    </header>
  );
}

