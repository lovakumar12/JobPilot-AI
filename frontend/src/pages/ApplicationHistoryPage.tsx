import { useQuery } from "@tanstack/react-query";
import { Clock, History, Search } from "lucide-react";
import { applicationsApi, searchApi } from "../api/client";

export function ApplicationHistoryPage() {
  const historyQuery = useQuery({
    queryKey: ["applications", "history"],
    queryFn: applicationsApi.getHistory,
  });

  const runsQuery = useQuery({
    queryKey: ["search", "runs"],
    queryFn: searchApi.listRuns,
  });

  const logs = historyQuery.data ?? [];
  const runs = runsQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          Application &amp; Search History
        </h1>
        <p className="text-sm text-slate-600">
          Immutable audit log of application state transitions and discovery
          runs.
        </p>
      </div>

      {/* Recent Discovery Runs */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <Search className="h-4 w-4 text-brand-600" />
          Recent Discovery Runs ({runs.length})
        </h2>
        {runs.length === 0 ? (
          <p className="text-xs text-slate-500">No search runs recorded yet.</p>
        ) : (
          <div className="space-y-2">
            {runs.map((run) => (
              <div
                key={run.id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-900">
                    {run.current_step}
                  </p>
                  <p className="text-slate-500">
                    Titles: {run.title_variations_json.join(", ")} · Sources:{" "}
                    {run.sources_queried_json.join(", ") || "Cache"}
                  </p>
                </div>
                <div className="text-slate-600 shrink-0">
                  {run.total_deduplicated} unique · ${run.actual_cost_usd.toFixed(4)}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Application Audit Timeline */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <History className="h-4 w-4 text-brand-600" />
          Application Audit Events ({logs.length})
        </h2>
        {logs.length === 0 ? (
          <p className="text-xs text-slate-500">
            No application audit events recorded yet.
          </p>
        ) : (
          <div className="space-y-2">
            {logs.map((ev) => (
              <div
                key={ev.id}
                className="rounded-lg border border-slate-200 p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-slate-900">
                      {ev.job_title} — {ev.company_name}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                      {ev.stage}
                    </span>
                    <span className="text-slate-500">
                      ({ev.application_status})
                    </span>
                  </div>
                  <p className="text-slate-600">{ev.message}</p>
                </div>
                <span className="inline-flex items-center gap-1 text-slate-400 shrink-0">
                  <Clock className="h-3.5 w-3.5" />
                  {new Date(ev.created_at).toLocaleString("en-IN", {
                    timeZone: "Asia/Kolkata",
                  })}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
