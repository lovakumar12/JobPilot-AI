import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  ExternalLink,
  FileCheck2,
  PauseCircle,
  PlayCircle,
  Rocket,
  Search,
  Send,
} from "lucide-react";
import {
  applicationsApi,
  resolveApiUrl,
  type ApplicationSummary,
} from "../api/client";

function statusBadgeCls(status: string): string {
  if (status === "CONFIRMED" || status === "SUBMITTED") {
    return "bg-emerald-50 text-emerald-700 border-emerald-200";
  }
  if (status === "MANUAL_ACTION_REQUIRED") {
    return "bg-amber-50 text-amber-800 border-amber-200";
  }
  if (status === "FAILED") {
    return "bg-red-50 text-red-700 border-red-200";
  }
  if (status === "READY_TO_SUBMIT") {
    return "bg-brand-50 text-brand-700 border-brand-200";
  }
  return "bg-slate-100 text-slate-800 border-slate-200";
}

export function ApplicationTrackerPage() {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [searchText, setSearchText] = useState("");
  const [sortBy, setSortBy] = useState("updated_at");
  const [sortDir, setSortDir] = useState("desc");
  const [selectedAppId, setSelectedAppId] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const autoStatusQuery = useQuery({
    queryKey: ["applications", "auto-apply-status"],
    queryFn: applicationsApi.getAutoApplyStatus,
  });

  const listQuery = useQuery<ApplicationSummary[]>({
    queryKey: ["applications", "list", statusFilter, searchText, sortBy, sortDir],
    queryFn: () =>
      applicationsApi.listApplications({
        status: statusFilter || undefined,
        q: searchText.trim() || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
      }),
  });

  const detailQuery = useQuery({
    queryKey: ["applications", "detail", selectedAppId],
    queryFn: () => applicationsApi.getDetail(selectedAppId!),
    enabled: Boolean(selectedAppId),
  });

  const toggleMutation = useMutation({
    mutationFn: (enabled: boolean) => applicationsApi.toggleAutoApply(enabled),
    onSuccess: (res) => {
      queryClient.setQueryData(["applications", "auto-apply-status"], res);
      setBanner(
        res.auto_apply_enabled
          ? "Auto-Apply enabled. Eligible applications can now submit automatically."
          : "Auto-Apply paused immediately.",
      );
    },
  });

  const batchPrepMutation = useMutation({
    mutationFn: () => applicationsApi.prepareShortlist(70, false),
    onSuccess: (res) => {
      setBanner(
        `Prepared ${res.prepared_count} application packet(s) (${res.skipped_cap} skipped by per-search cap).`,
      );
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err) => {
      setBanner(
        err instanceof Error ? err.message : "Batch preparation failed.",
      );
    },
  });

  const autoApplyBatchMutation = useMutation({
    mutationFn: () => applicationsApi.runAutoApplyBatch(),
    onSuccess: (res) => {
      setBanner(
        res.processed_count === 0
          ? "No eligible auto-apply jobs matched yet (score >= 55). Run a Search or verify your Candidate Vault."
          : `Auto-Apply run finished: ${res.submitted_or_confirmed} submitted/confirmed · ${res.manual_action_required} needs your action · ${res.failed} failed.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["matching"] });
    },
    onError: (err) => {
      setBanner(
        err instanceof Error ? err.message : "Auto-Apply batch failed.",
      );
    },
  });

  const submitSingleMutation = useMutation({
    mutationFn: (appId: string) => applicationsApi.submitSingle(appId),
    onSuccess: (detail) => {
      setBanner(
        `${detail.summary.job_title} at ${detail.summary.company_name}: ${detail.summary.status}${
          detail.summary.confirmation_ref
            ? ` (${detail.summary.confirmation_ref})`
            : ""
        }`,
      );
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err) => {
      setBanner(
        err instanceof Error ? err.message : "Failed to submit application.",
      );
    },
  });

  const manualDoneMutation = useMutation({
    mutationFn: (appId: string) =>
      applicationsApi.markManualSubmitted(appId, "MANUAL-SUBMITTED"),
    onSuccess: (detail) => {
      setBanner(
        `Recorded manual submission for ${detail.summary.job_title} at ${detail.summary.company_name}.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const statusUpdateMutation = useMutation({
    mutationFn: ({ appId, status }: { appId: string; status: string }) =>
      applicationsApi.updateStatus(appId, status),
    onSuccess: (detail) => {
      setBanner(
        `Updated ${detail.summary.job_title} at ${detail.summary.company_name} to ${detail.summary.status}.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const apps = listQuery.data ?? [];
  const autoStatus = autoStatusQuery.data;
  const autoEnabled = autoStatus?.auto_apply_enabled ?? false;
  const manualQueueCount = apps.filter(
    (a) => a.status === "MANUAL_ACTION_REQUIRED",
  ).length;

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Application Tracker &amp; Auto-Apply
          </h1>
          <p className="text-sm text-slate-600">
            Submit eligible applications via ATS APIs or Playwright form-filler,
            and resolve manual interruptions in one queue.
          </p>
        </div>

        <div className="flex flex-wrap gap-2 self-start">
          <button
            type="button"
            onClick={() =>
              void applicationsApi.downloadExport("csv", {
                status: statusFilter || undefined,
                q: searchText.trim() || undefined,
              })
            }
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
          <button
            type="button"
            onClick={() =>
              void applicationsApi.downloadExport("xlsx", {
                status: statusFilter || undefined,
                q: searchText.trim() || undefined,
              })
            }
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700"
          >
            <Download className="h-3.5 w-3.5" />
            Export Excel
          </button>
          <button
            type="button"
            disabled={batchPrepMutation.isPending}
            onClick={() => batchPrepMutation.mutate()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-60 text-slate-800 text-sm font-medium shrink-0"
          >
            <FileCheck2 className="h-4 w-4" />
            {batchPrepMutation.isPending
              ? "Preparing..."
              : "Prepare Top Matches (70+)"}
          </button>
        </div>
      </div>

      {/* Auto-Apply Control Bar */}
      <section className="bg-white rounded-xl border border-slate-200 p-4 sm:p-5 shadow-sm flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                autoEnabled ? "bg-emerald-500" : "bg-amber-500"
              }`}
            />
            <span className="text-sm font-semibold text-slate-900">
              Auto-Apply is {autoEnabled ? "Enabled" : "Paused"}
            </span>
          </div>
          <p className="text-xs text-slate-500">
            Submitted today (IST): {autoStatus?.submitted_today ?? 0} /{" "}
            {autoStatus?.daily_limit ?? 10} · Remaining:{" "}
            {autoStatus?.remaining_today ?? 10} · Needs Your Action:{" "}
            {manualQueueCount}
          </p>
          <p className="text-[11px] text-slate-400">
            Clicking Run Auto-Apply Batch auto-scores new jobs, prepares eligible packets (ATS &amp; public forms first), and submits automatically.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={toggleMutation.isPending}
            onClick={() => toggleMutation.mutate(!autoEnabled)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium border transition ${
              autoEnabled
                ? "bg-amber-50 border-amber-200 text-amber-800 hover:bg-amber-100"
                : "bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100"
            }`}
          >
            {autoEnabled ? (
              <>
                <PauseCircle className="h-4 w-4" />
                Pause Auto-Apply
              </>
            ) : (
              <>
                <PlayCircle className="h-4 w-4" />
                Enable Auto-Apply
              </>
            )}
          </button>

          <button
            type="button"
            disabled={!autoEnabled || autoApplyBatchMutation.isPending}
            onClick={() => autoApplyBatchMutation.mutate()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-50 text-white text-xs font-medium transition"
          >
            <Rocket className="h-4 w-4" />
            {autoApplyBatchMutation.isPending
              ? "Submitting..."
              : "Run Auto-Apply Batch"}
          </button>
        </div>
      </section>

      {banner && (
        <div
          role="status"
          className="rounded-lg bg-brand-50 border border-brand-200 px-4 py-3 text-sm text-brand-900"
        >
          {banner}
        </div>
      )}

      {/* Quick Queue Tabs & Search */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap gap-2">
          {[
            { label: "All", value: "" },
            {
              label: `Needs Your Action (${manualQueueCount})`,
              value: "MANUAL_ACTION_REQUIRED",
            },
            { label: "Prepared", value: "PREPARED" },
            { label: "Ready to Submit", value: "READY_TO_SUBMIT" },
            { label: "Submitted", value: "SUBMITTED" },
            { label: "Confirmed", value: "CONFIRMED" },
            { label: "Failed", value: "FAILED" },
            { label: "Rejected", value: "REJECTED" },
            { label: "Withdrawn", value: "WITHDRAWN" },
          ].map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => setStatusFilter(tab.value)}
              className={`px-3 py-1 rounded-full text-xs font-medium border ${
                statusFilter === tab.value
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search company, job title, or platform..."
              className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <select
            aria-label="Sort Applications"
            value={`${sortBy}:${sortDir}`}
            onChange={(e) => {
              const [col, dir] = e.target.value.split(":");
              setSortBy(col);
              setSortDir(dir);
            }}
            className="px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
          >
            <option value="updated_at:desc">Recently Updated</option>
            <option value="match_score:desc">Highest Match Score</option>
            <option value="posted_at:desc">Newest Posting Date</option>
            <option value="submitted_at:desc">Latest Submitted</option>
            <option value="company_name:asc">Company A–Z</option>
          </select>
        </div>
      </div>

      {apps.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          No applications in this view yet.
        </div>
      ) : (
        <div className="space-y-3">
          {apps.map((app) => {
            const canAutoSubmit =
              autoEnabled &&
              (app.status === "READY_TO_SUBMIT" || app.status === "PREPARED");
            const isManual = app.status === "MANUAL_ACTION_REQUIRED";
            return (
              <div
                key={app.id}
                className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2.5"
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h2 className="text-sm font-semibold text-slate-900">
                        {app.job_title} — {app.company_name}
                      </h2>
                      <span
                        className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${statusBadgeCls(app.status)}`}
                      >
                        {app.status}
                      </span>
                      {app.match_score !== null && (
                        <span className="text-xs text-slate-500">
                          Match: {app.match_score.toFixed(0)}/100
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Platform: {app.origin_platform} · Route:{" "}
                      {app.application_method}
                      {app.confirmation_ref
                        ? ` · Ref: ${app.confirmation_ref}`
                        : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 self-start">
                    {canAutoSubmit && (
                      <button
                        type="button"
                        disabled={submitSingleMutation.isPending}
                        onClick={() => submitSingleMutation.mutate(app.id)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-xs font-medium"
                      >
                        <Send className="h-3.5 w-3.5" />
                        Auto-Submit Now
                      </button>
                    )}
                    {isManual && (
                      <button
                        type="button"
                        disabled={manualDoneMutation.isPending}
                        onClick={() => manualDoneMutation.mutate(app.id)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Mark Applied Manually
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        setSelectedAppId((prev) =>
                          prev === app.id ? null : app.id,
                        )
                      }
                      className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium text-slate-700"
                    >
                      {selectedAppId === app.id ? "Hide Packet" : "Inspect Packet"}
                    </button>
                    <a
                      href={app.original_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium"
                    >
                      Open Job
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                    {app.status !== "WITHDRAWN" && app.status !== "REJECTED" && (
                      <select
                        aria-label={`Set status for ${app.job_title}`}
                        value=""
                        onChange={(e) => {
                          if (e.target.value) {
                            statusUpdateMutation.mutate({
                              appId: app.id,
                              status: e.target.value,
                            });
                          }
                        }}
                        className="px-2 py-1.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-700"
                      >
                        <option value="">Set Outcome...</option>
                        <option value="CONFIRMED">Mark Confirmed</option>
                        <option value="REJECTED">Mark Rejected</option>
                        <option value="WITHDRAWN">Mark Withdrawn</option>
                      </select>
                    )}
                  </div>
                </div>

                {app.blocker_reason && (
                  <div className="flex items-start gap-1.5 text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
                    <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>{app.blocker_reason}</span>
                  </div>
                )}

                {selectedAppId === app.id && detailQuery.data && (
                  <div className="mt-3 pt-3 border-t border-slate-200 space-y-3 text-xs">
                    <div className="flex flex-wrap gap-2">
                      {detailQuery.data.tailored_resume && (
                        <a
                          href={resolveApiUrl(
                            detailQuery.data.tailored_resume.signed_download_url,
                          )}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-slate-300 bg-slate-50 hover:bg-slate-100 font-medium text-slate-700"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download Tailored Resume
                        </a>
                      )}
                      {detailQuery.data.cover_letter && (
                        <a
                          href={resolveApiUrl(
                            detailQuery.data.cover_letter.signed_download_url,
                          )}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-slate-300 bg-slate-50 hover:bg-slate-100 font-medium text-slate-700"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download Cover Letter
                        </a>
                      )}
                    </div>

                    <div>
                      <p className="font-semibold text-slate-700 mb-1">
                        Mapped Fields &amp; Answers:
                      </p>
                      <ul className="space-y-1 text-slate-600">
                        {detailQuery.data.answers.map((ans) => (
                          <li key={ans.id}>
                            <strong>{ans.question_label}:</strong>{" "}
                            {ans.answer_value || (
                              <span className="text-amber-700">
                                [Missing — user input required]
                              </span>
                            )}{" "}
                            <span className="text-slate-400">({ans.source})</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    {detailQuery.data.logs.length > 0 && (
                      <div>
                        <p className="font-semibold text-slate-700 mb-1">
                          Audit Trail:
                        </p>
                        <ul className="space-y-1 text-slate-500">
                          {detailQuery.data.logs.map((log) => (
                            <li key={log.id}>
                              [{log.stage}] {log.message}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
