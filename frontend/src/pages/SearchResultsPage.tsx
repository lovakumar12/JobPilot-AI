import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Briefcase,
  CalendarCheck2,
  CalendarClock,
  ExternalLink,
  MapPin,
  Rocket,
  Search,
  Sparkles,
} from "lucide-react";
import {
  applicationsApi,
  matchingApi,
  type JobWithMatch,
  type RunMatchingSummary,
} from "../api/client";

function formatMethodBadge(method: string) {
  if (method === "ats_api") {
    return {
      label: "ATS API Auto-Apply",
      cls: "bg-emerald-50 text-emerald-700 border-emerald-200",
    };
  }
  if (method === "public_form") {
    return {
      label: "Public Form Auto-Fill",
      cls: "bg-brand-50 text-brand-700 border-brand-200",
    };
  }
  return {
    label: "Manual Action Queue",
    cls: "bg-amber-50 text-amber-800 border-amber-200",
  };
}

function formatCategoryBadge(category: string) {
  if (category === "Excellent") return "bg-emerald-100 text-emerald-800 border-emerald-200";
  if (category === "Good") return "bg-brand-100 text-brand-800 border-brand-200";
  if (category === "Possible") return "bg-amber-100 text-amber-800 border-amber-200";
  return "bg-slate-200 text-slate-700 border-slate-300";
}

export function SearchResultsPage({
  onSelectJob,
}: {
  onSelectJob: (jobId: string) => void;
}) {
  const queryClient = useQueryClient();
  const [searchText, setSearchText] = useState("");
  const [category, setCategory] = useState("");
  const [includeExcluded, setIncludeExcluded] = useState(false);
  const [includeMock, setIncludeMock] = useState(false);
  const [matchBanner, setMatchBanner] = useState<string | null>(null);

  const resultsQuery = useQuery<JobWithMatch[]>({
    queryKey: [
      "matching",
      "results",
      category,
      includeExcluded,
      includeMock,
      searchText,
    ],
    queryFn: () =>
      matchingApi.listResults({
        category: category || undefined,
        include_excluded: includeExcluded,
        include_mock: includeMock,
        q: searchText.trim() || undefined,
      }),
  });

  const evaluateMutation = useMutation({
    mutationFn: () => matchingApi.runMatching(false),
    onSuccess: (summary: RunMatchingSummary) => {
      setMatchBanner(
        `Evaluated ${summary.evaluated_count} job(s): ${summary.excellent_count} Excellent · ${summary.good_count} Good · ${summary.possible_count} Possible · ${summary.excluded_count} Excluded.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["matching"] });
    },
    onError: (err) => {
      setMatchBanner(
        err instanceof Error
          ? err.message
          : "Could not evaluate matches. Verify Candidate Vault first.",
      );
    },
  });

  const autoApplyMutation = useMutation({
    mutationFn: async () => {
      await applicationsApi.toggleAutoApply(true);
      return applicationsApi.runAutoApplyBatch();
    },
    onSuccess: (res) => {
      setMatchBanner(
        res.processed_count === 0
          ? "No eligible jobs matched yet (score >= 55). Run a Search or verify your Candidate Vault."
          : `Auto-Apply batch complete: ${res.submitted_or_confirmed} submitted/confirmed · ${res.manual_action_required} needs your action · ${res.failed} failed.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["matching"] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err) => {
      setMatchBanner(
        err instanceof Error ? err.message : "Auto-Apply failed. Verify Candidate Vault first.",
      );
    },
  });

  const items = resultsQuery.data ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Search Results</h1>
          <p className="text-sm text-slate-600">
            Showing {items.length} job(s) · Scores below 55 or failing hard
            filters are excluded by default.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            disabled={evaluateMutation.isPending}
            onClick={() => evaluateMutation.mutate()}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg border border-brand-600 text-brand-700 hover:bg-brand-50 disabled:opacity-60 text-sm font-medium transition"
          >
            <Sparkles className="h-4 w-4" />
            {evaluateMutation.isPending ? "Scoring..." : "Evaluate Matches"}
          </button>
          <button
            type="button"
            disabled={autoApplyMutation.isPending}
            onClick={() => autoApplyMutation.mutate()}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-sm font-medium transition"
          >
            <Rocket className="h-4 w-4" />
            {autoApplyMutation.isPending ? "Auto-Applying..." : "Auto-Apply Eligible Jobs"}
          </button>
        </div>
      </div>

      {matchBanner && (
        <div
          role="status"
          className="rounded-lg bg-brand-50 border border-brand-200 px-4 py-3 text-sm text-brand-900"
        >
          {matchBanner}
        </div>
      )}

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col lg:flex-row gap-3 lg:items-center">
        <div className="relative flex-1">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Filter by title, company, or location..."
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-sm"
          />
        </div>

        <select
          aria-label="Match Category Filter"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
        >
          <option value="">All Included Categories</option>
          <option value="Excellent">Excellent (85–100)</option>
          <option value="Good">Good (70–84)</option>
          <option value="Possible">Possible (55–69)</option>
          <option value="Excluded">Excluded (&lt;55 / Hard Filter)</option>
        </select>

        <div className="flex flex-wrap gap-4 text-xs text-slate-700 shrink-0">
          <label className="inline-flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={includeExcluded}
              onChange={(e) => setIncludeExcluded(e.target.checked)}
            />
            Include Excluded
          </label>
          <label className="inline-flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={includeMock}
              onChange={(e) => setIncludeMock(e.target.checked)}
            />
            Show [Mock] Dev Jobs
          </label>
        </div>
      </div>

      {/* Results List */}
      {resultsQuery.isLoading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          Loading discovered jobs...
        </div>
      ) : items.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          No jobs match the current filters. Run discovery or toggle Include
          Excluded.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map(({ job, match }) => {
            const method = formatMethodBadge(job.application_method);
            const verified = job.date_verification_status === "DATE_VERIFIED";
            return (
              <article
                key={job.id}
                className="bg-white rounded-xl border border-slate-200 p-4 sm:p-5 shadow-sm space-y-2.5"
              >
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h2 className="text-base font-semibold text-slate-900">
                        {job.title}
                      </h2>
                      {match && (
                        <span
                          className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${formatCategoryBadge(match.category)}`}
                        >
                          {match.total_score.toFixed(0)}/100 · {match.category}
                        </span>
                      )}
                      {job.is_mock && (
                        <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-purple-50 text-purple-700 border border-purple-200">
                          Mock Dev Data
                        </span>
                      )}
                      <span
                        className={`px-2 py-0.5 rounded text-[11px] font-medium border ${method.cls}`}
                      >
                        {method.label}
                      </span>
                    </div>
                    <p className="text-sm font-medium text-slate-700 mt-0.5">
                      {job.company_name} ·{" "}
                      <span className="text-slate-500 font-normal">
                        via {job.origin_platform} ({job.source_name})
                      </span>
                    </p>
                  </div>

                  <div className="flex items-center gap-2 self-start shrink-0">
                    <button
                      type="button"
                      onClick={() => onSelectJob(job.id)}
                      className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium"
                    >
                      View Match Details
                    </button>
                    <a
                      href={job.original_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium text-slate-700"
                    >
                      Apply Link
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="h-3.5 w-3.5 text-slate-400" />
                    {job.location || "Location unspecified"}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Briefcase className="h-3.5 w-3.5 text-slate-400" />
                    {job.employment_type || "Full-time"}
                    {job.experience_req ? ` · ${job.experience_req}` : ""}
                  </span>
                  {job.salary_text && (
                    <span className="font-medium text-slate-700">
                      {job.salary_text}
                    </span>
                  )}
                  <span
                    className={`inline-flex items-center gap-1 font-medium ${
                      verified ? "text-emerald-700" : "text-amber-700"
                    }`}
                  >
                    {verified ? (
                      <CalendarCheck2 className="h-3.5 w-3.5" />
                    ) : (
                      <CalendarClock className="h-3.5 w-3.5" />
                    )}
                    {verified && job.posted_at_ist
                      ? `Posted ${new Date(job.posted_at_ist).toLocaleDateString("en-IN", {
                          timeZone: "Asia/Kolkata",
                          day: "2-digit",
                          month: "short",
                          year: "numeric",
                        })} (IST)`
                      : "DATE_UNVERIFIED"}
                  </span>
                </div>

                {match ? (
                  <p className="text-xs text-slate-600">{match.explanation}</p>
                ) : (
                  <p className="text-xs text-slate-600 line-clamp-2">
                    {job.description}
                  </p>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
