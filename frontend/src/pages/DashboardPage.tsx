import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  DollarSign,
  FileText,
  Rocket,
  Search,
  ShieldCheck,
} from "lucide-react";
import { applicationsApi, candidateApi, healthApi } from "../api/client";
import type { ActivePage } from "../components/AppShell";
import { useAuth } from "../hooks/useAuth";

export function DashboardPage({
  onNavigate,
}: {
  onNavigate: (page: ActivePage) => void;
}) {
  const { user } = useAuth();

  const livenessQuery = useQuery({
    queryKey: ["health", "liveness"],
    queryFn: healthApi.getLiveness,
    refetchInterval: 30000,
  });

  const readinessQuery = useQuery({
    queryKey: ["health", "readiness"],
    queryFn: healthApi.getReadiness,
    refetchInterval: 30000,
  });

  const vaultQuery = useQuery({
    queryKey: ["candidate", "vault"],
    queryFn: candidateApi.getVault,
  });

  const metricsQuery = useQuery({
    queryKey: ["applications", "dashboard-metrics"],
    queryFn: applicationsApi.getDashboardMetrics,
  });

  const autoStatusQuery = useQuery({
    queryKey: ["applications", "auto-apply-status"],
    queryFn: applicationsApi.getAutoApplyStatus,
  });

  const apiHealthy = livenessQuery.data?.status === "ok";
  const dbReady = readinessQuery.data?.database === "connected";
  const profile = vaultQuery.data?.profile;
  const activeResume = vaultQuery.data?.resumes.find((r) => r.is_active);
  const metrics = metricsQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            JobPilot AI Dashboard
          </h1>
          <p className="text-sm text-slate-600">
            Live job discovery, match compatibility, application status, and
            cost monitoring.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-brand-50 text-brand-700 border border-brand-100 self-start">
          Environment: {user?.app_env ?? "development"}
        </span>
      </div>

      {/* Infrastructure & Vault Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">
              Backend API
            </span>
            {apiHealthy ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            ) : (
              <AlertTriangle className="h-4 w-4 text-amber-500" />
            )}
          </div>
          <p className="text-lg font-semibold text-slate-900">
            {livenessQuery.isLoading
              ? "Checking..."
              : apiHealthy
                ? "Online"
                : "Unavailable"}
          </p>
          <p className="text-xs text-slate-500">
            v{livenessQuery.data?.version ?? "—"}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">
              PostgreSQL
            </span>
            <Database
              className={`h-4 w-4 ${dbReady ? "text-emerald-600" : "text-amber-500"}`}
            />
          </div>
          <p className="text-lg font-semibold text-slate-900">
            {readinessQuery.isLoading
              ? "Checking..."
              : dbReady
                ? "Connected"
                : "Unreachable"}
          </p>
          <p className="text-xs text-slate-500">Schema ready</p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">
              Candidate Vault
            </span>
            <FileText
              className={`h-4 w-4 ${profile?.is_verified ? "text-emerald-600" : "text-amber-500"}`}
            />
          </div>
          <p className="text-lg font-semibold text-slate-900">
            {profile?.is_verified ? "Verified" : "Setup Needed"}
          </p>
          <p className="text-xs text-slate-500 truncate">
            {activeResume
              ? `${activeResume.version_label} · ${profile?.years_of_experience ?? 0} yrs`
              : "Upload resume PDF"}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">
              Auto-Apply
            </span>
            <ShieldCheck className="h-4 w-4 text-brand-600" />
          </div>
          <p className="text-lg font-semibold text-slate-900">
            {autoStatusQuery.data?.auto_apply_enabled ? "Enabled" : "Paused"}
          </p>
          <p className="text-xs text-slate-500">
            Today: {autoStatusQuery.data?.submitted_today ?? 0} /{" "}
            {autoStatusQuery.data?.daily_limit ?? 10}
          </p>
        </div>
      </div>

      {/* 8 Core Pipeline Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          {
            label: "Jobs Discovered Today",
            value: metrics?.jobs_discovered_today ?? 0,
          },
          {
            label: "Verified Fresh Jobs",
            value: metrics?.verified_fresh_jobs ?? 0,
          },
          { label: "Strong Matches (70+)", value: metrics?.strong_matches ?? 0 },
          {
            label: "Applications Submitted",
            value: metrics?.applications_submitted ?? 0,
          },
          {
            label: "Applications Confirmed",
            value: metrics?.applications_confirmed ?? 0,
          },
          {
            label: "Failed Applications",
            value: metrics?.failed_applications ?? 0,
          },
          {
            label: "Manual Actions Required",
            value: metrics?.manual_actions_required ?? 0,
          },
          {
            label: "API Spend (Month)",
            value: `$${(metrics?.api_expenditure_month_usd ?? 0).toFixed(4)}`,
            icon: DollarSign,
          },
        ].map((card) => (
          <div
            key={card.label}
            className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm"
          >
            <span className="text-xs font-medium text-slate-500 block">
              {card.label}
            </span>
            <span className="text-2xl font-bold text-slate-900 mt-1 block">
              {card.value}
            </span>
          </div>
        ))}
      </div>

      {/* Quick Launch Actions */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Quick Actions
          </h2>
          <p className="text-xs text-slate-600 mt-0.5">
            Run a fresh search, inspect matches, or review applications needing
            your action.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate("vault")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-medium"
          >
            <FileText className="h-4 w-4" />
            Open Resume &amp; Vault
          </button>
          <button
            type="button"
            onClick={() => onNavigate("search")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-xs font-medium"
          >
            <Search className="h-4 w-4" />
            New Job Search
          </button>
          <button
            type="button"
            onClick={() => onNavigate("tracker")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium"
          >
            <Rocket className="h-4 w-4" />
            Application Tracker
          </button>
        </div>
      </div>
    </div>
  );
}
