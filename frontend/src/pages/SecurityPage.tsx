import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CloudDownload, CloudUpload, Download, KeyRound, ShieldCheck } from "lucide-react";
import { securityApi } from "../api/client";

export function SecurityPage() {
  const [syncNotice, setSyncNotice] = useState<string | null>(null);
  const secQuery = useQuery({
    queryKey: ["security", "status"],
    queryFn: securityApi.getStatus,
  });

  const backupMutation = useMutation({
    mutationFn: () => securityApi.mongoBackup(),
    onSuccess: (res) => {
      setSyncNotice(
        `Synced to MongoDB Atlas (${res.database}.${res.collection}): ${res.resumes_count} resume(s), ${res.applications_count} application(s).`,
      );
    },
    onError: (err) => {
      setSyncNotice(err instanceof Error ? err.message : "MongoDB backup failed.");
    },
  });

  const restoreMutation = useMutation({
    mutationFn: () => securityApi.mongoRestore(),
    onSuccess: (res) => {
      setSyncNotice(
        res.restored
          ? `Restored backup (${res.restored_resumes ?? 0} resume(s)) from MongoDB Atlas.`
          : (res.reason ?? "No backup snapshot found."),
      );
    },
    onError: (err) => {
      setSyncNotice(err instanceof Error ? err.message : "MongoDB restore failed.");
    },
  });

  const info = secQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-brand-600" />
            Security &amp; Backups
          </h1>
          <p className="text-sm text-slate-600">
            Single-user authentication, credential isolation, and MongoDB Atlas / JSON workspace backups.
          </p>
        </div>

        <div className="flex flex-wrap gap-2 self-start">
          {info?.mongodb_configured && (
            <>
              <button
                type="button"
                disabled={backupMutation.isPending}
                onClick={() => backupMutation.mutate()}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-xs font-medium"
              >
                <CloudUpload className="h-4 w-4" />
                {backupMutation.isPending ? "Syncing..." : "Sync to MongoDB"}
              </button>
              <button
                type="button"
                disabled={restoreMutation.isPending}
                onClick={() => restoreMutation.mutate()}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-60 text-slate-700 text-xs font-medium"
              >
                <CloudDownload className="h-4 w-4" />
                {restoreMutation.isPending ? "Restoring..." : "Restore MongoDB"}
              </button>
            </>
          )}
          <button
            type="button"
            onClick={() => void securityApi.downloadBackup()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-sm font-medium"
          >
            <Download className="h-4 w-4" />
            Download JSON Backup
          </button>
        </div>
      </div>

      {syncNotice && (
        <div
          role="status"
          className="rounded-lg bg-brand-50 border border-brand-200 px-4 py-3 text-sm text-brand-900"
        >
          {syncNotice}
        </div>
      )}

      {info && (
        <>
          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
            <div>
              <span className="text-slate-500 block">Owner Account</span>
              <span className="font-semibold text-slate-900 text-sm">
                {info.single_user_email}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">Password Hashing</span>
              <span className="font-semibold text-slate-900 text-sm">
                {info.password_hashing}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">Document Storage</span>
              <span className="font-semibold text-slate-900 text-sm">
                {info.storage_backend.toUpperCase()} (Signed URLs)
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">Auth Rate Limiting</span>
              <span className="font-semibold text-slate-900 text-sm">
                {info.auth_rate_limit_attempts} attempts /{" "}
                {info.auth_rate_limit_window_seconds}s
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">LLM Provider</span>
              <span className="font-semibold text-slate-900 text-sm">
                {info.llm_provider} (Key configured:{" "}
                {info.llm_key_configured ? "Yes" : "No"})
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">Allowed CORS Origins</span>
              <span className="font-semibold text-slate-900 text-sm break-all">
                {info.cors_origins.join(", ")}
              </span>
            </div>
          </section>

          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-brand-600" />
              Server-Side Secret Status (Keys Never Exposed to Browser)
            </h2>
            <div className="flex flex-wrap gap-2 text-xs">
              {[
                { label: "MongoDB Atlas Backup", ok: Boolean(info.mongodb_configured) },
                { label: "AWS S3 Bucket", ok: info.s3_bucket_configured },
                { label: `LLM (${info.llm_provider})`, ok: info.llm_key_configured },
                { label: "RemoteOK (Free)", ok: Boolean(info.remoteok_enabled) },
                { label: "Jobicy (Free)", ok: Boolean(info.jobicy_enabled) },
                { label: "Himalayas (Free)", ok: Boolean(info.himalayas_enabled) },
                { label: "Remotive (Free)", ok: info.remotive_enabled },
                { label: "Arbeitnow (Free)", ok: info.arbeitnow_enabled },
                { label: "Serper.dev", ok: info.serper_configured },
                { label: "SerpApi", ok: info.serpapi_configured },
                { label: "JSearch API", ok: info.jsearch_configured },
                { label: "Adzuna", ok: info.adzuna_configured },
              ].map((item) => (
                <span
                  key={item.label}
                  className={`px-3 py-1 rounded-full font-medium border ${
                    item.ok
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : "bg-slate-50 text-slate-500 border-slate-200"
                  }`}
                >
                  {item.label}: {item.ok ? "Configured" : "Not Set"}
                </span>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
