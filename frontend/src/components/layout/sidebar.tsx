"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

interface SidebarProps {
  backendConnected: boolean;
  databaseStatus: string;
  neo4jConnected: boolean;
}

const navigationItems = [
  { label: "Overview", href: "/#overview", icon: "◫" },
  { label: "Services & topology", href: "/services", icon: "◇" },
  { label: "Telemetry events", href: "/#events", icon: "≋" },
];

function ConnectionRow({
  label,
  value,
  good,
}: {
  label: string;
  value: string;
  good: boolean;
}) {
  return (
    <div className="flex items-center gap-2">
      <span
        className={`inline-block h-2 w-2 rounded-full ${
          good ? "bg-emerald-400" : "bg-rose-400"
        }`}
        aria-hidden="true"
      />
      <span className="text-slate-400">{label}</span>
      <span className="ml-auto text-slate-500">{value}</span>
    </div>
  );
}

export default function Sidebar({
  backendConnected,
  databaseStatus,
  neo4jConnected,
}: SidebarProps) {
  const pathname = usePathname();
  const databaseConnected = databaseStatus === "connected";
  const onIncidentsPage = pathname.startsWith("/incidents");
  const onServicesPage = pathname.startsWith("/services");
  const onRemediationPage = pathname.startsWith("/remediation");

  return (
    <aside className="sidebar hidden w-64 shrink-0 flex-col border-r border-white/[0.07] px-5 py-6 lg:flex">
      <Link href="/" className="flex items-center gap-3 px-2">
        <div className="brand-mark">T</div>
        <div>
          <h1 className="font-semibold tracking-wide text-white">TraceRCA</h1>
          <p className="text-[10px] tracking-[0.2em] text-slate-500">
            OBSERVABILITY AI
          </p>
        </div>
      </Link>

      <div className="mt-10">
        <p className="nav-heading">WORKSPACE</p>
        <nav className="mt-3 space-y-1" aria-label="Workspace navigation">
          {navigationItems.map((item, index) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={
                (index === 0 && pathname === "/") ||
                (index === 1 && onServicesPage)
                  ? "page"
                  : undefined
              }
              className={`nav-link ${
                (index === 0 && pathname === "/") ||
                (index === 1 && onServicesPage)
                  ? "nav-link-active"
                  : ""
              }`}
            >
              <span aria-hidden="true">{item.icon}</span>
              {item.label}
            </Link>
          ))}
        </nav>
      </div>

      <div className="mt-9">
        <p className="nav-heading">PLATFORM</p>
        <div className="mt-3 space-y-1">
          <Link
            href="/incidents"
            aria-current={onIncidentsPage ? "page" : undefined}
            className={`nav-link ${onIncidentsPage ? "nav-link-active" : ""}`}
          >
            <span aria-hidden="true">⌁</span>
            RCA investigations
            <span className="ml-auto text-[9px]">B3</span>
          </Link>

          <Link
            href="/remediation"
            aria-current={onRemediationPage ? "page" : undefined}
            className={`nav-link ${
              onRemediationPage ? "nav-link-active" : ""
            }`}
          >
            <span aria-hidden="true">✧</span>
            Auto-healing
            <span className="ml-auto text-[9px]">PART 3</span>
          </Link>
        </div>
      </div>

      <div className="mt-auto rounded-xl border border-white/[0.08] bg-white/[0.025] p-4">
        <p className="text-xs font-medium text-slate-300">Data connections</p>
        <div className="mt-4 space-y-3 text-xs">
          <ConnectionRow
            label="FastAPI"
            value={backendConnected ? "Online" : "Offline"}
            good={backendConnected}
          />
          <ConnectionRow
            label="PostgreSQL"
            value={databaseStatus}
            good={databaseConnected}
          />
          <ConnectionRow
            label="Neo4j API"
            value={neo4jConnected ? "Online" : "Unknown"}
            good={neo4jConnected}
          />
        </div>
      </div>
    </aside>
  );
}
