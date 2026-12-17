import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  ExternalLink,
  FileText,
  Plus,
  ShieldAlert,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  candidateApi,
  resolveApiUrl,
  type CandidateProfileUpdatePayload,
  type CandidateVault,
  type SkillItem,
} from "../api/client";

const EMPTY_FORM: CandidateProfileUpdatePayload = {
  full_name: "",
  email: "",
  phone: "",
  location: "",
  years_of_experience: 0,
  headline: "",
  summary: "",
  linkedin_url: "",
  github_url: "",
  portfolio_url: "",
  default_cover_letter: "",
  work_authorization: "",
  notice_period: "",
  expected_salary_text: "",
  willing_to_relocate: null,
  common_answers_json: {},
  skills: [],
  is_verified: true,
};

export function ResumeManagementPage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<CandidateProfileUpdatePayload>(EMPTY_FORM);
  const [newSkill, setNewSkill] = useState("");
  const [newSkillCategory, setNewSkillCategory] = useState("ml_ai");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [versionLabel, setVersionLabel] = useState("");
  const [expandedTextId, setExpandedTextId] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(
    null,
  );

  const vaultQuery = useQuery<CandidateVault>({
    queryKey: ["candidate", "vault"],
    queryFn: candidateApi.getVault,
  });

  useEffect(() => {
    const data = vaultQuery.data;
    if (!data?.profile) {
      return;
    }
    const p = data.profile;
    setForm({
      full_name: p.full_name,
      email: p.email,
      phone: p.phone,
      location: p.location,
      years_of_experience: p.years_of_experience,
      headline: p.headline,
      summary: p.summary,
      linkedin_url: p.linkedin_url,
      github_url: p.github_url,
      portfolio_url: p.portfolio_url,
      default_cover_letter: p.default_cover_letter,
      work_authorization: p.work_authorization,
      notice_period: p.notice_period,
      expected_salary_text: p.expected_salary_text,
      willing_to_relocate: p.willing_to_relocate,
      common_answers_json: p.common_answers_json ?? {},
      skills: data.skills.map((s) => ({
        skill_name: s.skill_name,
        category: s.category,
        years_used: s.years_used ?? null,
        proficiency: s.proficiency ?? "",
      })),
      is_verified: true,
    });
  }, [vaultQuery.data]);

  const uploadMutation = useMutation({
    mutationFn: ({ file, label }: { file: File; label: string }) =>
      candidateApi.uploadResume(file, label, true),
    onSuccess: (updated) => {
      queryClient.setQueryData(["candidate", "vault"], updated);
      setSelectedFile(null);
      setVersionLabel("");
      setBanner({
        type: "ok",
        text: "Resume PDF uploaded, parsed, and set as active. Review details below and click Save & Verify Vault.",
      });
    },
    onError: (err) => {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Resume upload failed.",
      });
    },
  });

  const saveMutation = useMutation({
    mutationFn: (payload: CandidateProfileUpdatePayload) =>
      candidateApi.updateVault(payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["candidate", "vault"], updated);
      setBanner({
        type: "ok",
        text: "Candidate Vault saved and verified for automated matching and applications.",
      });
    },
    onError: (err) => {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to save Candidate Vault.",
      });
    },
  });

  const activateMutation = useMutation({
    mutationFn: (resumeId: string) => candidateApi.activateResume(resumeId),
    onSuccess: (updated) => {
      queryClient.setQueryData(["candidate", "vault"], updated);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (resumeId: string) => candidateApi.deleteResume(resumeId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["candidate", "vault"] });
    },
  });

  async function handlePreview(resumeId: string) {
    try {
      const signed = await candidateApi.getPreviewUrl(resumeId);
      window.open(resolveApiUrl(signed.url), "_blank", "noopener,noreferrer");
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof Error ? err.message : "Could not generate preview link.",
      });
    }
  }

  function handleUploadSubmit(event: FormEvent) {
    event.preventDefault();
    if (!selectedFile) {
      setBanner({ type: "err", text: "Please choose a PDF file first." });
      return;
    }
    setBanner(null);
    uploadMutation.mutate({ file: selectedFile, label: versionLabel });
  }

  function handleAddSkill() {
    const clean = newSkill.trim();
    if (!clean) {
      return;
    }
    const exists = form.skills.some(
      (s) => s.skill_name.toLowerCase() === clean.toLowerCase(),
    );
    if (exists) {
      setNewSkill("");
      return;
    }
    const nextSkill: SkillItem = {
      skill_name: clean,
      category: newSkillCategory,
    };
    setForm((prev) => ({ ...prev, skills: [...prev.skills, nextSkill] }));
    setNewSkill("");
  }

  function handleRemoveSkill(skillName: string) {
    setForm((prev) => ({
      ...prev,
      skills: prev.skills.filter((s) => s.skill_name !== skillName),
    }));
  }

  function handleSaveVault(event: FormEvent) {
    event.preventDefault();
    setBanner(null);
    saveMutation.mutate({ ...form, is_verified: true });
  }

  const profile = vaultQuery.data?.profile;
  const resumes = vaultQuery.data?.resumes ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Resume &amp; Candidate Vault
          </h1>
          <p className="text-sm text-slate-600">
            Upload your resume once, verify extracted facts, and store one-time
            answers for automated applications.
          </p>
        </div>

        {profile?.is_verified ? (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200 self-start">
            <CheckCircle2 className="h-3.5 w-3.5" />
            Vault Verified
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-amber-50 text-amber-800 border border-amber-200 self-start">
            <ShieldAlert className="h-3.5 w-3.5" />
            Verification Needed
          </span>
        )}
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

      {/* Upload Resume Card */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-3 flex items-center gap-2">
          <Upload className="h-4 w-4 text-brand-600" />
          Upload Resume PDF
        </h2>
        <form
          onSubmit={handleUploadSubmit}
          className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end"
        >
          <div>
            <label
              htmlFor="resume-file"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              PDF File (max 5 MB)
            </label>
            <input
              id="resume-file"
              type="file"
              accept="application/pdf,.pdf"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-slate-700 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-medium file:bg-brand-50 file:text-brand-700 hover:file:bg-brand-100"
            />
          </div>

          <div>
            <label
              htmlFor="version-label"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Version Label (optional)
            </label>
            <input
              id="version-label"
              type="text"
              value={versionLabel}
              onChange={(e) => setVersionLabel(e.target.value)}
              placeholder="e.g., AI Engineer 2026"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-brand-600"
            />
          </div>

          <button
            type="submit"
            disabled={uploadMutation.isPending}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-sm font-medium transition"
          >
            <Upload className="h-4 w-4" />
            {uploadMutation.isPending ? "Uploading..." : "Upload & Parse PDF"}
          </button>
        </form>

        {/* Uploaded Versions */}
        {resumes.length > 0 && (
          <div className="mt-5 pt-5 border-t border-slate-200 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Saved Resume Versions ({resumes.length})
            </h3>
            {resumes.map((resume) => (
              <div
                key={resume.id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3.5"
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <FileText className="h-4 w-4 text-brand-600 shrink-0" />
                      <span className="font-medium text-sm text-slate-900 truncate">
                        {resume.version_label}
                      </span>
                      {resume.is_active && (
                        <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-brand-100 text-brand-700">
                          Active
                        </span>
                      )}
                      {resume.is_verified && (
                        <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700">
                          Verified
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {resume.original_filename} ·{" "}
                      {(resume.file_size_bytes / 1024).toFixed(1)} KB ·{" "}
                      {resume.storage_backend.toUpperCase()}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap">
                    <button
                      type="button"
                      onClick={() => handlePreview(resume.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 text-xs font-medium text-slate-700"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Preview PDF
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedTextId((prev) =>
                          prev === resume.id ? null : resume.id,
                        )
                      }
                      className="px-2.5 py-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 text-xs font-medium text-slate-700"
                    >
                      {expandedTextId === resume.id
                        ? "Hide Text"
                        : "Extracted Text"}
                    </button>
                    {!resume.is_active && (
                      <button
                        type="button"
                        onClick={() => activateMutation.mutate(resume.id)}
                        className="px-2.5 py-1.5 rounded-md bg-brand-600 hover:bg-brand-700 text-xs font-medium text-white"
                      >
                        Set Active
                      </button>
                    )}
                    <button
                      type="button"
                      aria-label={`Delete ${resume.version_label}`}
                      onClick={() => deleteMutation.mutate(resume.id)}
                      className="p-1.5 rounded-md border border-red-200 text-red-600 hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {expandedTextId === resume.id && (
                  <pre className="mt-3 p-3 rounded-md bg-white border border-slate-200 text-xs text-slate-700 whitespace-pre-wrap max-h-56 overflow-y-auto">
                    {resume.extracted_text || "No selectable text found in PDF."}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Candidate Vault Profile Form */}
      <form
        onSubmit={handleSaveVault}
        className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6 shadow-sm space-y-5"
      >
        <h2 className="text-base font-semibold text-slate-900">
          Verified Candidate Details &amp; One-Time Application Vault
        </h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label
              htmlFor="full_name"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Full Name
            </label>
            <input
              id="full_name"
              type="text"
              required
              value={form.full_name}
              onChange={(e) =>
                setForm((p) => ({ ...p, full_name: e.target.value }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="vault_email"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Application Email
            </label>
            <input
              id="vault_email"
              type="email"
              required
              value={form.email}
              onChange={(e) =>
                setForm((p) => ({ ...p, email: e.target.value }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="phone"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Phone Number
            </label>
            <input
              id="phone"
              type="text"
              value={form.phone}
              onChange={(e) =>
                setForm((p) => ({ ...p, phone: e.target.value }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="location"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Current Location
            </label>
            <input
              id="location"
              type="text"
              value={form.location}
              onChange={(e) =>
                setForm((p) => ({ ...p, location: e.target.value }))
              }
              placeholder="Bengaluru, India"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="years_of_experience"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Years of Experience
            </label>
            <input
              id="years_of_experience"
              type="number"
              step="0.5"
              min="0"
              max="50"
              value={form.years_of_experience}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  years_of_experience: Number(e.target.value) || 0,
                }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="headline"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Target Headline
            </label>
            <input
              id="headline"
              type="text"
              value={form.headline}
              onChange={(e) =>
                setForm((p) => ({ ...p, headline: e.target.value }))
              }
              placeholder="AI / GenAI Engineer"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="linkedin_url"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              LinkedIn URL
            </label>
            <input
              id="linkedin_url"
              type="url"
              value={form.linkedin_url}
              onChange={(e) =>
                setForm((p) => ({ ...p, linkedin_url: e.target.value }))
              }
              placeholder="https://linkedin.com/in/..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="github_url"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              GitHub URL
            </label>
            <input
              id="github_url"
              type="url"
              value={form.github_url}
              onChange={(e) =>
                setForm((p) => ({ ...p, github_url: e.target.value }))
              }
              placeholder="https://github.com/..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="portfolio_url"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Portfolio / Website
            </label>
            <input
              id="portfolio_url"
              type="url"
              value={form.portfolio_url}
              onChange={(e) =>
                setForm((p) => ({ ...p, portfolio_url: e.target.value }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
        </div>

        {/* One-Time Declarations */}
        <div className="pt-4 border-t border-slate-200">
          <h3 className="text-sm font-semibold text-slate-800 mb-3">
            One-Time Application Declarations (Never Guessed)
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label
                htmlFor="work_authorization"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Work Authorization
              </label>
              <input
                id="work_authorization"
                type="text"
                value={form.work_authorization}
                onChange={(e) =>
                  setForm((p) => ({ ...p, work_authorization: e.target.value }))
                }
                placeholder="Authorized in India"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="notice_period"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Notice Period
              </label>
              <input
                id="notice_period"
                type="text"
                value={form.notice_period}
                onChange={(e) =>
                  setForm((p) => ({ ...p, notice_period: e.target.value }))
                }
                placeholder="Immediate / 30 days"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="expected_salary_text"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Expected Salary (Optional)
              </label>
              <input
                id="expected_salary_text"
                type="text"
                value={form.expected_salary_text}
                onChange={(e) =>
                  setForm((p) => ({
                    ...p,
                    expected_salary_text: e.target.value,
                  }))
                }
                placeholder="e.g., 18-24 LPA"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="willing_to_relocate"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Willing to Relocate
              </label>
              <select
                id="willing_to_relocate"
                value={
                  form.willing_to_relocate === null
                    ? ""
                    : String(form.willing_to_relocate)
                }
                onChange={(e) =>
                  setForm((p) => ({
                    ...p,
                    willing_to_relocate:
                      e.target.value === "" ? null : e.target.value === "true",
                  }))
                }
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
              >
                <option value="">Unspecified</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </select>
            </div>
          </div>
        </div>

        {/* Skills Inventory */}
        <div className="pt-4 border-t border-slate-200">
          <h3 className="text-sm font-semibold text-slate-800 mb-2">
            Verified Technical Skills ({form.skills.length})
          </h3>
          <div className="flex flex-wrap gap-2 mb-3">
            {form.skills.map((skill) => (
              <span
                key={skill.skill_name}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-brand-50 text-brand-700 border border-brand-100"
              >
                {skill.skill_name}
                <button
                  type="button"
                  aria-label={`Remove ${skill.skill_name}`}
                  onClick={() => handleRemoveSkill(skill.skill_name)}
                  className="hover:text-brand-900"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ))}
          </div>

          <div className="flex flex-col sm:flex-row gap-2 max-w-lg">
            <input
              type="text"
              value={newSkill}
              onChange={(e) => setNewSkill(e.target.value)}
              placeholder="Add skill (e.g., LangGraph)"
              className="flex-1 px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
            <select
              value={newSkillCategory}
              onChange={(e) => setNewSkillCategory(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
            >
              <option value="ml_ai">ML / AI</option>
              <option value="language">Language</option>
              <option value="framework">Framework</option>
              <option value="database">Database</option>
              <option value="cloud">Cloud / DevOps</option>
              <option value="tool">Tool</option>
            </select>
            <button
              type="button"
              onClick={handleAddSkill}
              className="inline-flex items-center justify-center gap-1 px-3 py-2 rounded-lg border border-slate-300 hover:bg-slate-100 text-sm font-medium text-slate-700"
            >
              <Plus className="h-4 w-4" />
              Add
            </button>
          </div>
        </div>

        {/* Summary & Optional Default Cover Letter */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-4 border-t border-slate-200">
          <div>
            <label
              htmlFor="summary"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Professional Summary
            </label>
            <textarea
              id="summary"
              rows={4}
              value={form.summary}
              onChange={(e) =>
                setForm((p) => ({ ...p, summary: e.target.value }))
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="default_cover_letter"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Default Cover Letter / Template (Optional)
            </label>
            <textarea
              id="default_cover_letter"
              rows={4}
              value={form.default_cover_letter}
              onChange={(e) =>
                setForm((p) => ({ ...p, default_cover_letter: e.target.value }))
              }
              placeholder="Optional base cover letter reused or tailored for applications..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saveMutation.isPending}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-sm font-medium transition"
          >
            <CheckCircle2 className="h-4 w-4" />
            {saveMutation.isPending ? "Saving..." : "Save & Verify Vault"}
          </button>
        </div>
      </form>
    </div>
  );
}
