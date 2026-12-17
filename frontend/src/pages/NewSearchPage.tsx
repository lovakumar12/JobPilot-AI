import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Calculator,
  CheckCircle2,
  Loader2,
  Play,
  Plus,
  Search,
  X,
} from "lucide-react";
import {
  searchApi,
  type JobSearchRun,
  type SearchEstimate,
  type StartSearchPayload,
} from "../api/client";
import type { ActivePage } from "../components/AppShell";

const PRESET_TITLES = [
  "AI Engineer",
  "ML Engineer",
  "Data Scientist",
  "AI Analyst",
  "GenAI Engineer",
  "LLM Engineer",
  "Python AI Engineer",
];

const PRESET_LOCATIONS = [
  "Hyderabad",
  "Bengaluru",
  "Chennai",
  "Pune",
  "Mumbai",
  "India",
  "Remote",
];

const EMPLOYMENT_OPTIONS = ["Full-time", "Contract", "Internship"];

export function NewSearchPage({
  onNavigate,
}: {
  onNavigate: (page: ActivePage) => void;
}) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<StartSearchPayload>({
    name: "Default Search",
    titles: [
      "AI Engineer",
      "ML Engineer",
      "GenAI Engineer",
      "LLM Engineer",
      "Python AI Engineer",
    ],
    min_experience: 0,
    max_experience: 5,
    locations: PRESET_LOCATIONS,
    date_filter: "last_3_days",
    custom_days: 7,
    employment_types: ["Full-time"],
    min_salary: null,
    target_count: 50,
    greenhouse_boards: [],
    lever_companies: [],
    include_mock: false,
    include_unverified_dates: true,
    force_refresh: false,
  });

  const [customTitle, setCustomTitle] = useState("");
  const [ghInput, setGhInput] = useState("");
  const [leverInput, setLeverInput] = useState("");
  const [estimate, setEstimate] = useState<SearchEstimate | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const prefsQuery = useQuery({
    queryKey: ["search", "preferences"],
    queryFn: searchApi.getPreferences,
  });

  const sourcesQuery = useQuery({
    queryKey: ["search", "sources"],
    queryFn: searchApi.getSources,
  });

  useEffect(() => {
    const p = prefsQuery.data;
    if (!p) return;
    setForm((prev) => ({
      ...prev,
      name: p.name,
      titles: p.titles.length ? p.titles : prev.titles,
      min_experience: p.min_experience,
      max_experience: p.max_experience,
      locations: p.locations.length ? p.locations : prev.locations,
      date_filter: p.date_filter,
      custom_days: p.custom_days ?? 7,
      employment_types: p.employment_types.length
        ? p.employment_types
        : prev.employment_types,
      min_salary: p.min_salary ?? null,
      target_count: p.target_count === 100 ? 100 : 50,
    }));
  }, [prefsQuery.data]);

  const activeRunQuery = useQuery<JobSearchRun>({
    queryKey: ["search", "run", activeRunId],
    queryFn: () => searchApi.getRun(activeRunId!),
    enabled: Boolean(activeRunId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "completed" || status === "failed" ? false : 1000;
    },
  });

  useEffect(() => {
    if (activeRunQuery.data?.status === "completed") {
      void queryClient.invalidateQueries({ queryKey: ["search", "jobs"] });
    }
  }, [activeRunQuery.data?.status, queryClient]);

  function buildPayload(): StartSearchPayload {
    return {
      ...form,
      greenhouse_boards: ghInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      lever_companies: leverInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    };
  }

  const estimateMutation = useMutation({
    mutationFn: (payload: StartSearchPayload) => searchApi.estimateSearch(payload),
    onSuccess: (data) => {
      setErrorMsg(null);
      setEstimate(data);
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Failed to estimate search.");
    },
  });

  const launchMutation = useMutation({
    mutationFn: async (payload: StartSearchPayload) => {
      await searchApi.savePreferences(payload);
      return searchApi.startRun(payload);
    },
    onSuccess: (run) => {
      setErrorMsg(null);
      setActiveRunId(run.id);
      void queryClient.invalidateQueries({ queryKey: ["search", "jobs"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Failed to launch job search.");
    },
  });

  function toggleValue(list: string[], value: string): string[] {
    return list.includes(value)
      ? list.filter((item) => item !== value)
      : [...list, value];
  }

  function addCustomTitle() {
    const clean = customTitle.trim();
    if (!clean || form.titles.includes(clean)) {
      setCustomTitle("");
      return;
    }
    setForm((prev) => ({ ...prev, titles: [...prev.titles, clean] }));
    setCustomTitle("");
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (form.titles.length === 0) {
      setErrorMsg("Select at least one job title.");
      return;
    }
    launchMutation.mutate(buildPayload());
  }

  const run = activeRunQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">New Job Search</h1>
        <p className="text-sm text-slate-600">
          Configure titles, experience, Indian/Remote locations, and date window
          to discover fresh verified jobs.
        </p>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700"
        >
          {errorMsg}
        </div>
      )}

      {/* Live Discovery Progress */}
      {run && (
        <section className="bg-white rounded-xl border border-brand-200 p-5 shadow-sm space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div className="flex items-center gap-2">
              {run.status === "completed" ? (
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
              ) : (
                <Loader2 className="h-5 w-5 text-brand-600 animate-spin" />
              )}
              <span className="font-semibold text-slate-900 text-sm">
                {run.current_step}
              </span>
            </div>
            <span className="text-xs font-medium text-slate-500">
              {run.progress_pct}% · Status: {run.status.toUpperCase()}
            </span>
          </div>

          <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
            <div
              className={`h-full transition-all duration-300 ${
                run.status === "failed" ? "bg-red-500" : "bg-brand-600"
              }`}
              style={{ width: `${run.progress_pct}%` }}
            />
          </div>

          {run.error_message && (
            <p className="text-xs text-red-600">{run.error_message}</p>
          )}

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1 text-xs">
            <div className="rounded-lg bg-slate-50 p-2.5">
              <span className="text-slate-500 block">Fetched</span>
              <span className="font-semibold text-slate-900 text-sm">
                {run.total_fetched}
              </span>
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5">
              <span className="text-slate-500 block">Deduplicated</span>
              <span className="font-semibold text-slate-900 text-sm">
                {run.total_deduplicated}
              </span>
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5">
              <span className="text-slate-500 block">Date Verified</span>
              <span className="font-semibold text-slate-900 text-sm">
                {run.total_verified_fresh}
              </span>
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5">
              <span className="text-slate-500 block">New Saved</span>
              <span className="font-semibold text-slate-900 text-sm">
                {run.total_saved}
              </span>
            </div>
          </div>

          {run.status === "completed" && (
            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={() => onNavigate("results")}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium"
              >
                View Discovered Jobs
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          )}
        </section>
      )}

      <form
        onSubmit={handleSubmit}
        className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm space-y-6"
      >
        {/* Target Job Titles */}
        <div>
          <label className="block text-sm font-semibold text-slate-800 mb-2">
            Target Job Titles
          </label>
          <div className="flex flex-wrap gap-2 mb-3">
            {PRESET_TITLES.map((title) => {
              const selected = form.titles.includes(title);
              return (
                <button
                  key={title}
                  type="button"
                  onClick={() =>
                    setForm((p) => ({
                      ...p,
                      titles: toggleValue(p.titles, title),
                    }))
                  }
                  className={`px-3 py-1.5 rounded-full text-xs font-medium border transition ${
                    selected
                      ? "bg-brand-600 text-white border-brand-600"
                      : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {title}
                </button>
              );
            })}
            {form.titles
              .filter((t) => !PRESET_TITLES.includes(t))
              .map((custom) => (
                <span
                  key={custom}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-medium bg-brand-50 text-brand-700 border border-brand-200"
                >
                  {custom}
                  <button
                    type="button"
                    onClick={() =>
                      setForm((p) => ({
                        ...p,
                        titles: p.titles.filter((x) => x !== custom),
                      }))
                    }
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
          </div>

          <div className="flex gap-2 max-w-md">
            <input
              type="text"
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              placeholder="Add custom title..."
              className="flex-1 px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
            <button
              type="button"
              onClick={addCustomTitle}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-slate-300 hover:bg-slate-100 text-sm font-medium"
            >
              <Plus className="h-4 w-4" />
              Add
            </button>
          </div>
        </div>

        {/* Experience, Date Filter, Target Count */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <label
              htmlFor="min_exp"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Min Experience (yrs)
            </label>
            <input
              id="min_exp"
              type="number"
              step="0.5"
              min="0"
              max="30"
              value={form.min_experience}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  min_experience: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="max_exp"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Max Experience (yrs)
            </label>
            <input
              id="max_exp"
              type="number"
              step="0.5"
              min="0"
              max="40"
              value={form.max_experience}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  max_experience: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="date_filter"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Posting Date (Asia/Kolkata)
            </label>
            <select
              id="date_filter"
              value={form.date_filter}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  date_filter: e.target.value as StartSearchPayload["date_filter"],
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
            >
              <option value="today">Today</option>
              <option value="yesterday">Yesterday</option>
              <option value="last_3_days">Last 3 Days</option>
              <option value="custom">Custom Days</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="target_count"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Target Job Count
            </label>
            <select
              id="target_count"
              value={form.target_count}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  target_count: Number(e.target.value) === 100 ? 100 : 50,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
            >
              <option value={50}>50 jobs</option>
              <option value={100}>100 jobs</option>
            </select>
          </div>
        </div>

        {/* Locations & Employment Types */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div>
            <span className="block text-xs font-semibold text-slate-700 mb-2">
              Preferred Locations
            </span>
            <div className="flex flex-wrap gap-2">
              {PRESET_LOCATIONS.map((loc) => {
                const selected = form.locations.includes(loc);
                return (
                  <button
                    key={loc}
                    type="button"
                    onClick={() =>
                      setForm((p) => ({
                        ...p,
                        locations: toggleValue(p.locations, loc),
                      }))
                    }
                    className={`px-3 py-1 rounded-lg text-xs font-medium border ${
                      selected
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-white text-slate-700 border-slate-300"
                    }`}
                  >
                    {loc}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <span className="block text-xs font-semibold text-slate-700 mb-2">
              Employment Type
            </span>
            <div className="flex flex-wrap gap-2">
              {EMPLOYMENT_OPTIONS.map((emp) => {
                const selected = form.employment_types.includes(emp);
                return (
                  <button
                    key={emp}
                    type="button"
                    onClick={() =>
                      setForm((p) => ({
                        ...p,
                        employment_types: toggleValue(p.employment_types, emp),
                      }))
                    }
                    className={`px-3 py-1 rounded-lg text-xs font-medium border ${
                      selected
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-white text-slate-700 border-slate-300"
                    }`}
                  >
                    {emp}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Direct Company ATS Boards (Free APIs) */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-3 border-t border-slate-200">
          <div>
            <label
              htmlFor="gh_boards"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Greenhouse Board Slugs (optional, comma-separated)
            </label>
            <input
              id="gh_boards"
              type="text"
              value={ghInput}
              onChange={(e) => setGhInput(e.target.value)}
              placeholder="e.g., anthropic, scaleai"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="lever_slugs"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Lever Company Slugs (optional, comma-separated)
            </label>
            <input
              id="lever_slugs"
              type="text"
              value={leverInput}
              onChange={(e) => setLeverInput(e.target.value)}
              placeholder="e.g., mistral, cohere"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
        </div>

        {/* Discovery Options */}
        <div className="flex flex-wrap gap-5 text-xs text-slate-700">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={form.include_unverified_dates}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  include_unverified_dates: e.target.checked,
                }))
              }
            />
            Include listings labeled DATE_UNVERIFIED
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={form.include_mock}
              onChange={(e) =>
                setForm((p) => ({ ...p, include_mock: e.target.checked }))
              }
            />
            Include clearly tagged [Mock] dev jobs
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={form.force_refresh}
              onChange={(e) =>
                setForm((p) => ({ ...p, force_refresh: e.target.checked }))
              }
            />
            Bypass recent search cache
          </label>
        </div>

        {/* Configured Sources & Cost Estimate */}
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-700">
              Configured Discovery Adapters
            </span>
            <button
              type="button"
              onClick={() => estimateMutation.mutate(buildPayload())}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 text-xs font-medium text-slate-700"
            >
              <Calculator className="h-3.5 w-3.5" />
              Estimate API Cost
            </button>
          </div>

          <div className="flex flex-wrap gap-2">
            {(sourcesQuery.data ?? []).map((src) => (
              <span
                key={src.source_key}
                className={`px-2.5 py-1 rounded-md text-xs font-medium border ${
                  src.configured
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-white text-slate-400 border-slate-200"
                }`}
              >
                {src.display_name} ·{" "}
                {src.configured ? "Ready" : "Key not set"}
              </span>
            ))}
          </div>

          {estimate && (
            <div className="text-xs text-slate-700 pt-2 border-t border-slate-200">
              <strong>Pre-run Estimate:</strong> {estimate.estimated_requests}{" "}
              API request(s) · Estimated cost:{" "}
              <strong>${estimate.estimated_cost_usd.toFixed(4)}</strong> · Title
              variations: {estimate.title_variations.join(", ")}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-3">
          <button
            type="submit"
            disabled={launchMutation.isPending}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-sm font-medium transition"
          >
            {launchMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4" />
            )}
            <Search className="h-4 w-4 hidden sm:inline" />
            Start Job Discovery
          </button>
        </div>
      </form>
    </div>
  );
}
