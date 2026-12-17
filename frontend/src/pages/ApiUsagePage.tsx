import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertOctagon, DollarSign, ShieldCheck } from "lucide-react";
import { settingsApi } from "../api/client";

export function ApiUsagePage() {
  const queryClient = useQueryClient();

  const usageQuery = useQuery({
    queryKey: ["settings", "usage"],
    queryFn: settingsApi.getUsage,
  });

  const settingsQuery = useQuery({
    queryKey: ["settings", "system"],
    queryFn: settingsApi.getSettings,
  });

  const toggleStopMutation = useMutation({
    mutationFn: (stop: boolean) => {
      const current = settingsQuery.data;
      if (!current) throw new Error("Settings not loaded.");
      return settingsApi.updateSettings({
        ...current,
        emergency_cost_stop: stop,
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  const usage = usageQuery.data;
  const stopActive = usage?.emergency_cost_stop ?? false;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          API &amp; Cost Usage
        </h1>
        <p className="text-sm text-slate-600">
          Track provider expenditure against daily and monthly budgets with an
          emergency kill switch.
        </p>
      </div>

      {/* Emergency Switch */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-start gap-3">
          {stopActive ? (
            <AlertOctagon className="h-6 w-6 text-red-600 shrink-0" />
          ) : (
            <ShieldCheck className="h-6 w-6 text-emerald-600 shrink-0" />
          )}
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Emergency Cost Stop: {stopActive ? "ACTIVE (Blocked)" : "Normal"}
            </h2>
            <p className="text-xs text-slate-500">
              Immediately halts paid discovery API requests and optional LLM
              calls when enabled.
            </p>
          </div>
        </div>
        <button
          type="button"
          disabled={!settingsQuery.data || toggleStopMutation.isPending}
          onClick={() => toggleStopMutation.mutate(!stopActive)}
          className={`px-4 py-2 rounded-lg text-xs font-medium border transition ${
            stopActive
              ? "bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100"
              : "bg-red-50 border-red-200 text-red-700 hover:bg-red-100"
          }`}
        >
          {stopActive ? "Resume API Calls" : "Trigger Emergency Stop"}
        </button>
      </section>

      {/* Spend Summary */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">
              Today&apos;s Spend
            </span>
            <DollarSign className="h-4 w-4 text-brand-600" />
          </div>
          <p className="text-2xl font-bold text-slate-900">
            ${(usage?.daily_spend_usd ?? 0).toFixed(4)}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Daily cap: ${(usage?.daily_budget_usd ?? 1.5).toFixed(2)}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">
              Monthly Spend
            </span>
            <DollarSign className="h-4 w-4 text-brand-600" />
          </div>
          <p className="text-2xl font-bold text-slate-900">
            ${(usage?.monthly_spend_usd ?? 0).toFixed(4)}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Monthly cap: ${(usage?.monthly_budget_usd ?? 10).toFixed(2)}
          </p>
        </div>
      </div>

      {/* Provider Breakdown */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          Monthly Breakdown by Provider
        </h2>
        {(usage?.by_provider ?? []).length === 0 ? (
          <p className="text-xs text-slate-500">No API usage recorded yet.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {usage!.by_provider.map((item) => (
              <div
                key={item.provider}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
              >
                <p className="font-semibold text-slate-900 uppercase">
                  {item.provider}
                </p>
                <p className="text-slate-600 mt-1">
                  Requests: {item.requests} · Est. ${item.estimated_cost_usd.toFixed(4)}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
