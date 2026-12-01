"use client";

import type { ReactNode } from "react";
import Sidebar from "./sidebar";
import Topbar from "./topbar";

interface AppShellProps {
  children: ReactNode;
  backendConnected: boolean;
  databaseStatus: string;
  neo4jConnected: boolean;
  onRefresh: () => void;
}

export default function AppShell({
  children,
  backendConnected,
  databaseStatus,
  neo4jConnected,
  onRefresh,
}: AppShellProps) {
  return (
    <main className="min-h-screen bg-[#080b12] text-slate-100">
      <div className="flex min-h-screen">
        <Sidebar
          backendConnected={backendConnected}
          databaseStatus={databaseStatus}
          neo4jConnected={neo4jConnected}
        />

        <div className="min-w-0 flex-1">
          <Topbar
            backendConnected={backendConnected}
            databaseConnected={databaseStatus === "connected"}
            onRefresh={onRefresh}
          />

          {children}
        </div>
      </div>
    </main>
  );
}
