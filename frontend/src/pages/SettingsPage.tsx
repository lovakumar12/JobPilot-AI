import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save, Settings } from "lucide-react";
import { settingsApi, type SystemSettings } from "../api/client";

const DEFAULT_SETTINGS: SystemSettings = {
  auto_apply_enabled: false,
  emergency_cost_stop: false,
  max_results_per_search: 100,
  max_ai_evals_per_search: 20,
  max_tailored_resumes_per_search: 10,
  daily_application_limit: 10,
  daily_api_budget_usd: 1.5,
  monthly_api_budget_usd: 10.0,
  weight_skills: 0.3,
  weight_experience: 0.25,
  weight_responsibilities: 0.2,
  weight_projects_domain: 0.15,
  weight_preferences: 0.1,
};

export function SettingsPage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<SystemSettings>(DEFAULT_SETTINGS);
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(
    null,
  );

  const settingsQuery = useQuery({
    queryKey: ["settings", "system"],
    queryFn: settingsApi.getSettings,
  });

  useEffect(() => {
    if (settingsQuery.data) {
      setForm(settingsQuery.data);
    }
  }, [settingsQuery.data]);

  const saveMutation = useMutation({
    mutationFn: (payload: SystemSettings) => settingsApi.updateSettings(payload),
    onSuccess: (saved) => {
      queryClient.setQueryData(["settings", "system"], saved);
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      setBanner({ type: "ok", text: "System settings and weights saved." });
    },
    onError: (err) => {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to save settings.",
      });
    },
  });

  const weightSum =
    form.weight_skills +
    form.weight_experience +
    form.weight_responsibilities +
    form.weight_projects_domain +
    form.weight_preferences;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBanner(null);
    saveMutation.mutate(form);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <Settings className="h-6 w-6 text-brand-600" />
          System Settings &amp; Limits
        </h1>
        <p className="text-sm text-slate-600">
          Configure safety caps, daily/monthly API budgets, and matching score
          weights.
        </p>
      </div>

      {banner && (
        <div
          role={banner.type === "err" ? "alert" : "status"}
          className={`rounded-lg px-4 py-3 text-sm border ${
            banner.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          {banner.text}
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm space-y-6"
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label
              htmlFor="daily_application_limit"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Daily Application Limit
            </label>
            <input
              id="daily_application_limit"
              type="number"
              min="0"
              max="100"
              value={form.daily_application_limit}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  daily_application_limit: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="max_results_per_search"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Max Results / Search
            </label>
            <input
              id="max_results_per_search"
              type="number"
              min="1"
              max="200"
              value={form.max_results_per_search}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  max_results_per_search: Number(e.target.value) || 50,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="max_ai_evals"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Max AI Job Evals / Search
            </label>
            <input
              id="max_ai_evals"
              type="number"
              min="0"
              max="100"
              value={form.max_ai_evals_per_search}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  max_ai_evals_per_search: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="max_tailored"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Max Tailored Resumes / Search
            </label>
            <input
              id="max_tailored"
              type="number"
              min="0"
              max="50"
              value={form.max_tailored_resumes_per_search}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  max_tailored_resumes_per_search: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="daily_budget"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Daily API Budget (USD)
            </label>
            <input
              id="daily_budget"
              type="number"
              step="0.25"
              min="0"
              value={form.daily_api_budget_usd}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  daily_api_budget_usd: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="monthly_budget"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Monthly API Budget (USD)
            </label>
            <input
              id="monthly_budget"
              type="number"
              step="0.5"
              min="0"
              value={form.monthly_api_budget_usd}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  monthly_api_budget_usd: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
        </div>

        {/* Matching Weights */}
        <div className="pt-4 border-t border-slate-200 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Matching Weights (Must Sum to 1.00)
            </h2>
            <span
              className={`text-xs font-semibold ${
                Math.abs(weightSum - 1.0) <= 0.01
                  ? "text-emerald-700"
                  : "text-red-600"
              }`}
            >
              Current Sum: {weightSum.toFixed(2)}
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {[
              { label: "Skills", key: "weight_skills" as const },
              { label: "Experience", key: "weight_experience" as const },
              {
                label: "Responsibilities",
                key: "weight_responsibilities" as const,
              },
              {
                label: "Projects/Domain",
                key: "weight_projects_domain" as const,
              },
              { label: "Preferences", key: "weight_preferences" as const },
            ].map((item) => (
              <div key={item.key}>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  {item.label}
                </label>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  value={form[item.key]}
                  onChange={(e) =>
                    setForm((p) => ({
                      ...p,
                      [item.key]: Number(e.target.value) || 0,
                    }))
                  }
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saveMutation.isPending}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-sm font-medium"
          >
            <Save className="h-4 w-4" />
            {saveMutation.isPending ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>
    </div>
  );
}
