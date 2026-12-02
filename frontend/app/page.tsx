"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  Bookmark,
  Briefcase,
  CheckCircle2,
  FileText,
  LayoutDashboard,
  LogOut,
  Settings,
  Shield,
  Sparkles,
  Users,
} from "lucide-react";
import { Badge, Button } from "@/components/ui";
import { AdminUsersAndSourcesPanel, SuperAdminPanel } from "@/features/AdminPanels";
import { AuthGate } from "@/features/AuthGate";
import {
  AllJobsPanel,
  MatchesPanel,
  OverviewPanel,
  SavedAndApplicationsPanel,
} from "@/features/JobsAndMatchesPanel";
import {
  MyCVPanel,
  NotificationsAndTelegramPanel,
  UserSettingsPanel,
} from "@/features/ProfileAndSettingsPanel";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";
import type { DashboardOverview } from "@/types/api";

type PageKey =
  | "overview"
  | "jobs"
  | "matches"
  | "cv"
  | "saved"
  | "applications"
  | "notifications"
  | "settings"
  | "analytics"
  | "admin-users"
  | "admin-sources"
  | "admin-health"
  | "super-admins"
  | "super-settings"
  | "super-audit";

export default function DashboardPage() {
  const { user, loading, setSession, logout } = useAuth();
  const [page, setPage] = useState<PageKey>("overview");
  const [overview, setOverview] = useState<DashboardOverview | null>(null);

  const loadOverview = useCallback(async () => {
    if (!user) return;
    try {
      setOverview(await api.overview());
    } catch {
      // ignore transient fetch errors
    }
  }, [user]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading workspace...
      </div>
    );
  }

  if (!user) {
    return <AuthGate onSuccess={setSession} />;
  }

  const userNav: Array<{ key: PageKey; label: string; icon: React.ReactNode }> = [
    { key: "overview", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" /> },
    { key: "jobs", label: "All jobs", icon: <Briefcase className="h-4 w-4" /> },
    { key: "matches", label: "AI matches", icon: <Sparkles className="h-4 w-4" /> },
    { key: "cv", label: "My CV", icon: <FileText className="h-4 w-4" /> },
    { key: "saved", label: "Saved jobs", icon: <Bookmark className="h-4 w-4" /> },
    { key: "applications", label: "Applications", icon: <CheckCircle2 className="h-4 w-4" /> },
    { key: "notifications", label: "Notifications", icon: <Bell className="h-4 w-4" /> },
    { key: "settings", label: "Settings", icon: <Settings className="h-4 w-4" /> },
    { key: "analytics", label: "Analytics", icon: <BarChart3 className="h-4 w-4" /> },
  ];

  const adminNav: Array<{ key: PageKey; label: string; icon: React.ReactNode }> =
    user.role === "admin" || user.role === "super_admin"
      ? [
          { key: "admin-users", label: "Users & invites", icon: <Users className="h-4 w-4" /> },
          { key: "admin-sources", label: "Sources", icon: <Briefcase className="h-4 w-4" /> },
          { key: "admin-health", label: "System health", icon: <Activity className="h-4 w-4" /> },
        ]
      : [];

  const superNav: Array<{ key: PageKey; label: string; icon: React.ReactNode }> =
    user.role === "super_admin"
      ? [
          { key: "super-admins", label: "Admins", icon: <Shield className="h-4 w-4" /> },
          { key: "super-settings", label: "Global & AI usage", icon: <Settings className="h-4 w-4" /> },
          { key: "super-audit", label: "Audit log", icon: <FileText className="h-4 w-4" /> },
        ]
      : [];

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="w-full border-b border-slate-200 bg-white p-4 md:w-64 md:border-b-0 md:border-r">
        <div className="mb-6">
          <h1 className="text-base font-bold text-slate-900">AI Job Hunter</h1>
          <p className="mt-0.5 text-xs text-slate-500">{user.email}</p>
          <Badge className="mt-1.5">{user.role}</Badge>
        </div>

        <nav className="space-y-1">
          {userNav.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setPage(item.key)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                page === item.key
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              {item.icon}
              {item.label}
            </button>
          ))}

          {adminNav.length > 0 && (
            <>
              <p className="px-3 pt-4 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Admin
              </p>
              {adminNav.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setPage(item.key)}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                    page === item.key
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  {item.icon}
                  {item.label}
                </button>
              ))}
            </>
          )}

          {superNav.length > 0 && (
            <>
              <p className="px-3 pt-4 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Super Admin
              </p>
              {superNav.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setPage(item.key)}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                    page === item.key
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  {item.icon}
                  {item.label}
                </button>
              ))}
            </>
          )}
        </nav>

        <div className="mt-6 border-t border-slate-200 pt-4">
          <Button variant="outline" size="sm" onClick={logout} className="w-full">
            <LogOut className="h-4 w-4" /> Sign Out
          </Button>
        </div>
      </aside>

      <main className="flex-1 p-6">
        <div className="mx-auto max-w-5xl">
          {page === "overview" && <OverviewPanel overview={overview} />}
          {page === "analytics" && <OverviewPanel overview={overview} />}
          {page === "jobs" && <AllJobsPanel onChanged={() => void loadOverview()} />}
          {page === "matches" && <MatchesPanel onChanged={() => void loadOverview()} />}
          {page === "cv" && <MyCVPanel />}
          {page === "saved" && <SavedAndApplicationsPanel mode="saved" onChanged={() => void loadOverview()} />}
          {page === "applications" && <SavedAndApplicationsPanel mode="applications" onChanged={() => void loadOverview()} />}
          {page === "notifications" && <NotificationsAndTelegramPanel />}
          {page === "settings" && <UserSettingsPanel />}
          {page === "admin-users" && <AdminUsersAndSourcesPanel section="users" />}
          {page === "admin-sources" && <AdminUsersAndSourcesPanel section="sources" />}
          {page === "admin-health" && <AdminUsersAndSourcesPanel section="health" />}
          {page === "super-admins" && <SuperAdminPanel section="admins" />}
          {page === "super-settings" && <SuperAdminPanel section="settings" />}
          {page === "super-audit" && <SuperAdminPanel section="audit" />}
        </div>
      </main>
    </div>
  );
}
