import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Briefcase,
  CalendarCheck2,
  CalendarClock,
  CheckCircle2,
  Download,
  ExternalLink,
  FileCheck2,
  MapPin,
  Sparkles,
} from "lucide-react";
import {
  applicationsApi,
  matchingApi,
  resolveApiUrl,
  type ApplicationDetail,
} from "../api/client";

function ScoreBar({
  label,
  weight,
  score,
}: {
  label: string;
  weight: string;
  score: number;
}) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-slate-700">
          {label} <span className="text-slate-400">({weight})</span>
        </span>
        <span className="font-semibold text-slate-900">{score.toFixed(0)}/100</span>
      </div>
      <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
        <div
          className="h-full bg-brand-600 rounded-full"
          style={{ width: `${Math.min(100, Math.max(0, score))}%` }}
        />
      </div>
    </div>
  );
}

export function JobDetailsPage({
  jobId,
  onBack,
}: {
  jobId: string;
  onBack: () => void;
}) {
  const queryClient = useQueryClient();
  const [packet, setPacket] = useState<ApplicationDetail | null>(null);
  const [prepError, setPrepError] = useState<string | null>(null);
  const [draftAnswers, setDraftAnswers] = useState<Record<string, string>>({});

  const detailsQuery = useQuery({
    queryKey: ["matching", "job", jobId],
    queryFn: () => matchingApi.getJobDetails(jobId),
  });

  const prepareMutation = useMutation({
    mutationFn: () => applicationsApi.prepareForJob(jobId, false),
    onSuccess: (detail) => {
      setPrepError(null);
      setPacket(detail);
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err) => {
      setPrepError(
        err instanceof Error ? err.message : "Failed to prepare application packet.",
      );
    },
  });

  const saveAnswersMutation = useMutation({
    mutationFn: () => {
      if (!packet) throw new Error("No prepared packet.");
      const updates = Object.entries(draftAnswers)
        .filter(([, v]) => v.trim())
        .map(([field_name, answer_value]) => ({
          field_name,
          answer_value,
          save_to_vault: true,
        }));
      return applicationsApi.updateAnswers(packet.summary.id, updates);
    },
    onSuccess: (detail) => {
      setPacket(detail);
      setDraftAnswers({});
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  if (detailsQuery.isLoading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        Loading job details...
      </div>
    );
  }

  if (!detailsQuery.data) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:text-brand-700"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Search Results
        </button>
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          Job listing not found.
        </div>
      </div>
    );
  }

  const { job, match } = detailsQuery.data;
  const verified = job.date_verification_status === "DATE_VERIFIED";

  return (
    <div className="space-y-6">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:text-brand-700"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Search Results
      </button>

      {/* Header Card */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h1 className="text-xl sm:text-2xl font-bold text-slate-900">
                {job.title}
              </h1>
              {job.is_mock && (
                <span className="px-2 py-0.5 rounded text-xs font-semibold bg-purple-50 text-purple-700 border border-purple-200">
                  Mock Dev Data
                </span>
              )}
            </div>
            <p className="text-sm font-medium text-slate-700 mt-1">
              {job.company_name} ·{" "}
              <span className="text-slate-500 font-normal">
                Origin: {job.origin_platform} (Source: {job.source_name})
              </span>
            </p>
          </div>

          <div className="flex flex-wrap gap-2 self-start shrink-0">
            <button
              type="button"
              disabled={prepareMutation.isPending}
              onClick={() => prepareMutation.mutate()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-sm font-medium"
            >
              <FileCheck2 className="h-4 w-4" />
              {prepareMutation.isPending
                ? "Preparing..."
                : "Prepare Application Packet"}
            </button>
            <a
              href={job.original_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium"
            >
              Open Original Job
              <ExternalLink className="h-4 w-4" />
            </a>
          </div>
        </div>

        {prepError && (
          <div
            role="alert"
            className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700"
          >
            {prepError}
          </div>
        )}

        <div className="flex flex-wrap gap-4 text-xs text-slate-600">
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
            <span className="font-medium text-slate-800">{job.salary_text}</span>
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
              ? `Posted ${new Date(job.posted_at_ist).toLocaleString("en-IN", {
                  timeZone: "Asia/Kolkata",
                })} IST`
              : "DATE_UNVERIFIED"}
          </span>
        </div>
      </section>

      {/* Compatibility Breakdown */}
      {match ? (
        <section className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-brand-600" />
                Resume Compatibility Breakdown
              </h2>
              <p className="text-xs text-slate-500">
                Weighted score indicates resume-to-role alignment, not probability
                of getting hired.
              </p>
            </div>
            <div className="text-left sm:text-right">
              <span className="text-2xl font-bold text-slate-900">
                {match.total_score.toFixed(1)}
              </span>
              <span className="text-sm text-slate-500"> / 100 · </span>
              <span className="text-sm font-semibold text-brand-700">
                {match.category}
              </span>
            </div>
          </div>

          {/* Hard Filter Check */}
          <div
            className={`rounded-lg border p-3.5 text-xs ${
              match.hard_filter_passed
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : "bg-red-50 border-red-200 text-red-800"
            }`}
          >
            <div className="flex items-center gap-2 font-semibold">
              {match.hard_filter_passed ? (
                <CheckCircle2 className="h-4 w-4" />
              ) : (
                <AlertTriangle className="h-4 w-4" />
              )}
              Hard Eligibility Filters:{" "}
              {match.hard_filter_passed ? "Passed" : "Failed"}
            </div>
            {match.hard_filter_reasons.length > 0 && (
              <ul className="list-disc pl-5 mt-1 space-y-0.5">
                {match.hard_filter_reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            )}
          </div>

          {/* 5 Weighted Bars */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <ScoreBar
              label="Technical Skill Match"
              weight="30%"
              score={match.skills_score}
            />
            <ScoreBar
              label="Relevant Experience"
              weight="25%"
              score={match.experience_score}
            />
            <ScoreBar
              label="Job Responsibilities"
              weight="20%"
              score={match.responsibilities_score}
            />
            <ScoreBar
              label="Projects & Domain"
              weight="15%"
              score={match.projects_domain_score}
            />
            <ScoreBar
              label="Location & Preferences"
              weight="10%"
              score={match.preferences_score}
            />
          </div>

          {/* Skills & Gaps */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-200">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-700 mb-2">
                Matched Skills ({match.matched_skills.length})
              </h3>
              <div className="flex flex-wrap gap-1.5">
                {match.matched_skills.length > 0 ? (
                  match.matched_skills.map((s) => (
                    <span
                      key={s}
                      className="px-2 py-0.5 rounded-full text-xs bg-emerald-50 text-emerald-700 border border-emerald-200"
                    >
                      {s}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-slate-400">None identified</span>
                )}
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-700 mb-2">
                Skill Gaps ({match.missing_skills.length})
              </h3>
              <div className="flex flex-wrap gap-1.5">
                {match.missing_skills.length > 0 ? (
                  match.missing_skills.map((s) => (
                    <span
                      key={s}
                      className="px-2 py-0.5 rounded-full text-xs bg-amber-50 text-amber-800 border border-amber-200"
                    >
                      {s}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-slate-400">No gaps detected</span>
                )}
              </div>
            </div>
          </div>

          <div className="rounded-lg bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-700">
            <strong>Match Summary:</strong> {match.explanation}
          </div>
        </section>
      ) : (
        <section className="bg-white rounded-xl border border-slate-200 p-5 text-sm text-slate-600">
          This job has not been evaluated against your Candidate Vault yet. Run{" "}
          <strong>Evaluate Matches</strong> on the Search Results page.
        </section>
      )}

      {/* Prepared Application Packet */}
      {packet && (
        <section className="bg-white rounded-xl border border-brand-200 p-5 sm:p-6 shadow-sm space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Prepared Application Packet
              </h2>
              <p className="text-xs text-slate-500">
                Status: <strong>{packet.summary.status}</strong> · Method:{" "}
                {packet.summary.application_method}
              </p>
            </div>

            <div className="flex flex-wrap gap-2">
              {packet.tailored_resume && (
                <a
                  href={resolveApiUrl(packet.tailored_resume.signed_download_url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium text-slate-700"
                >
                  <Download className="h-3.5 w-3.5" />
                  Tailored Resume PDF
                </a>
              )}
              {packet.cover_letter && (
                <a
                  href={resolveApiUrl(packet.cover_letter.signed_download_url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium text-slate-700"
                >
                  <Download className="h-3.5 w-3.5" />
                  Cover Letter PDF
                </a>
              )}
            </div>
          </div>

          {packet.summary.blocker_reason && (
            <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-xs text-amber-800">
              <strong>Action / Blocker Note:</strong>{" "}
              {packet.summary.blocker_reason}
            </div>
          )}

          {packet.answers.some((a) => a.needs_user_input) && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
              <h3 className="text-xs font-semibold text-slate-800">
                Missing Required Declarations (Saved Once to Candidate Vault)
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {packet.answers
                  .filter((a) => a.needs_user_input)
                  .map((ans) => (
                    <div key={ans.id}>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        {ans.question_label}
                      </label>
                      <input
                        type="text"
                        value={draftAnswers[ans.field_name] ?? ""}
                        onChange={(e) =>
                          setDraftAnswers((prev) => ({
                            ...prev,
                            [ans.field_name]: e.target.value,
                          }))
                        }
                        placeholder="Enter verified value..."
                        className="w-full px-3 py-1.5 rounded-md border border-slate-300 text-xs bg-white"
                      />
                    </div>
                  ))}
              </div>
              <button
                type="button"
                disabled={saveAnswersMutation.isPending}
                onClick={() => saveAnswersMutation.mutate()}
                className="px-3 py-1.5 rounded-md bg-brand-600 hover:bg-brand-700 text-white text-xs font-medium"
              >
                {saveAnswersMutation.isPending
                  ? "Updating..."
                  : "Save Answers & Re-check Eligibility"}
              </button>
            </div>
          )}

          {packet.cover_letter && (
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3.5">
              <p className="text-xs font-semibold text-slate-700 mb-1">
                Tailored Cover Letter Preview
              </p>
              <pre className="text-xs text-slate-700 whitespace-pre-wrap font-sans">
                {packet.cover_letter.content_text}
              </pre>
            </div>
          )}
        </section>
      )}

      {/* Full Description */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-3">
          Job Description
        </h2>
        <div className="text-sm text-slate-700 whitespace-pre-wrap leading-relaxed">
          {job.description || "No description provided by source."}
        </div>
      </section>
    </div>
  );
}
