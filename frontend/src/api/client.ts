/** Typed HTTP client for JobPilot AI FastAPI backend. */

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "jobpilot_access_token";

export function getStoredToken(): string | null {
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  onUnauthorized?: () => void,
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  const isFormData =
    typeof FormData !== "undefined" && options.body instanceof FormData;
  if (!headers.has("Content-Type") && options.body && !isFormData) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && onUnauthorized) {
    onUnauthorized();
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody.detail) {
        detail = errBody.detail;
      }
    } catch {
      // Ignore non-JSON error payloads
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function resolveApiUrl(urlOrPath: string): string {
  if (urlOrPath.startsWith("http://") || urlOrPath.startsWith("https://")) {
    return urlOrPath;
  }
  const baseOrigin = API_BASE_URL.replace(/\/api\/v1\/?$/, "");
  return `${baseOrigin}${urlOrPath}`;
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface ReadinessStatus {
  status: string;
  database: string;
  timestamp: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface UserProfile {
  email: string;
  role: string;
  app_env: string;
  auto_apply_enabled: boolean;
  daily_application_limit: number;
  max_results_per_search: number;
}

export const healthApi = {
  getLiveness: () => apiFetch<HealthStatus>("/health"),
  getReadiness: () => apiFetch<ReadinessStatus>("/health/ready"),
};

export const authApi = {
  login: (email: string, password: string) =>
    apiFetch<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  getMe: (onUnauthorized?: () => void) =>
    apiFetch<UserProfile>("/auth/me", {}, onUnauthorized),
};

export interface SkillItem {
  id?: string;
  skill_name: string;
  normalized_name?: string;
  category: string;
  years_used?: number | null;
  proficiency?: string;
}

export interface ResumeItem {
  id: string;
  version_label: string;
  original_filename: string;
  storage_backend: string;
  file_size_bytes: number;
  sha256_checksum: string;
  extracted_text: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface CandidateProfile {
  id: string;
  full_name: string;
  email: string;
  phone: string;
  location: string;
  years_of_experience: number;
  headline: string;
  summary: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  default_cover_letter: string;
  work_authorization: string;
  notice_period: string;
  expected_salary_text: string;
  willing_to_relocate: boolean | null;
  common_answers_json: Record<string, string>;
  is_verified: boolean;
  verified_at: string | null;
  updated_at: string;
}

export interface CandidateVault {
  profile: CandidateProfile | null;
  skills: SkillItem[];
  resumes: ResumeItem[];
}

export interface CandidateProfileUpdatePayload {
  full_name: string;
  email: string;
  phone: string;
  location: string;
  years_of_experience: number;
  headline: string;
  summary: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  default_cover_letter: string;
  work_authorization: string;
  notice_period: string;
  expected_salary_text: string;
  willing_to_relocate: boolean | null;
  common_answers_json: Record<string, string>;
  skills: SkillItem[];
  is_verified: boolean;
}

export interface SignedUrlPayload {
  url: string;
  expires_in: number;
}

export const candidateApi = {
  getVault: () => apiFetch<CandidateVault>("/candidate/vault"),
  updateVault: (payload: CandidateProfileUpdatePayload) =>
    apiFetch<CandidateVault>("/candidate/vault", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  uploadResume: (file: File, versionLabel: string, setActive = true) => {
    const form = new FormData();
    form.append("file", file);
    form.append("version_label", versionLabel);
    form.append("set_active", String(setActive));
    return apiFetch<CandidateVault>("/candidate/resumes", {
      method: "POST",
      body: form,
    });
  },
  activateResume: (resumeId: string) =>
    apiFetch<CandidateVault>(`/candidate/resumes/${resumeId}/activate`, {
      method: "PATCH",
    }),
  deleteResume: (resumeId: string) =>
    apiFetch<void>(`/candidate/resumes/${resumeId}`, {
      method: "DELETE",
    }),
  getPreviewUrl: (resumeId: string) =>
    apiFetch<SignedUrlPayload>(`/candidate/resumes/${resumeId}/preview-url`),
};

export interface JobSearchPreferences {
  id?: string;
  name: string;
  titles: string[];
  min_experience: number;
  max_experience: number;
  locations: string[];
  date_filter: "today" | "yesterday" | "last_3_days" | "custom";
  custom_days?: number | null;
  employment_types: string[];
  min_salary?: number | null;
  target_count: 50 | 100;
}

export interface StartSearchPayload extends JobSearchPreferences {
  greenhouse_boards: string[];
  lever_companies: string[];
  include_mock: boolean;
  include_unverified_dates: boolean;
  force_refresh: boolean;
  run_sync?: boolean;
}

export interface SourceStatus {
  source_key: string;
  display_name: string;
  source_type: string;
  configured: boolean;
  supports_auto_apply: boolean;
  estimated_cost_per_request_usd: number;
}

export interface SearchEstimate {
  title_variations: string[];
  estimated_requests: number;
  estimated_cost_usd: number;
  sources: Array<{
    source_key: string;
    display_name: string;
    source_type: string;
    estimated_requests: number;
    estimated_cost_usd: number;
  }>;
}

export interface JobSearchRun {
  id: string;
  status: string;
  title_variations_json: string[];
  sources_queried_json: string[];
  total_fetched: number;
  total_deduplicated: number;
  total_verified_fresh: number;
  total_saved: number;
  estimated_cost_usd: number;
  actual_cost_usd: number;
  progress_pct: number;
  current_step: string;
  error_message: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface JobListing {
  id: string;
  external_job_id: string;
  source_name: string;
  origin_platform: string;
  company_name: string;
  title: string;
  location: string;
  employment_type: string;
  experience_req: string;
  min_exp_years: number | null;
  max_exp_years: number | null;
  description: string;
  salary_text: string;
  posted_at_ist: string | null;
  discovered_at: string;
  original_url: string;
  canonical_url: string;
  application_method: string;
  date_verification_status: string;
  is_expired: boolean;
  is_mock: boolean;
}

export const searchApi = {
  getSources: () => apiFetch<SourceStatus[]>("/search/sources"),
  getPreferences: () => apiFetch<JobSearchPreferences>("/search/preferences"),
  savePreferences: (payload: StartSearchPayload) =>
    apiFetch<JobSearchPreferences>("/search/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  estimateSearch: (payload: StartSearchPayload) =>
    apiFetch<SearchEstimate>("/search/estimate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startRun: (payload: StartSearchPayload) =>
    apiFetch<JobSearchRun>("/search/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRun: (runId: string) => apiFetch<JobSearchRun>(`/search/runs/${runId}`),
  listRuns: () => apiFetch<JobSearchRun[]>("/search/runs"),
  listJobs: (params?: {
    date_status?: string;
    platform?: string;
    include_mock?: boolean;
    q?: string;
  }) => {
    const query = new URLSearchParams();
    if (params?.date_status) query.set("date_status", params.date_status);
    if (params?.platform) query.set("platform", params.platform);
    if (params?.include_mock !== undefined)
      query.set("include_mock", String(params.include_mock));
    if (params?.q) query.set("q", params.q);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiFetch<JobListing[]>(`/search/jobs${suffix}`);
  },
};

export interface JobMatch {
  id: string;
  job_id: string;
  hard_filter_passed: boolean;
  hard_filter_reasons: string[];
  skills_score: number;
  experience_score: number;
  responsibilities_score: number;
  projects_domain_score: number;
  preferences_score: number;
  total_score: number;
  category: "Excellent" | "Good" | "Possible" | "Excluded" | string;
  matched_skills: string[];
  missing_skills: string[];
  explanation: string;
  llm_enriched: boolean;
  updated_at: string;
}

export interface JobWithMatch {
  job: JobListing;
  match: JobMatch | null;
}

export interface RunMatchingSummary {
  evaluated_count: number;
  excellent_count: number;
  good_count: number;
  possible_count: number;
  excluded_count: number;
  llm_calls_used: number;
}

export interface MatchingWeights {
  weight_skills: number;
  weight_experience: number;
  weight_responsibilities: number;
  weight_projects_domain: number;
  weight_preferences: number;
}

export const matchingApi = {
  runMatching: (useLlmEnrichment = false) =>
    apiFetch<RunMatchingSummary>("/matching/run", {
      method: "POST",
      body: JSON.stringify({ use_llm_enrichment: useLlmEnrichment }),
    }),
  listResults: (params?: {
    category?: string;
    include_excluded?: boolean;
    include_mock?: boolean;
    q?: string;
  }) => {
    const query = new URLSearchParams();
    if (params?.category) query.set("category", params.category);
    if (params?.include_excluded !== undefined)
      query.set("include_excluded", String(params.include_excluded));
    if (params?.include_mock !== undefined)
      query.set("include_mock", String(params.include_mock));
    if (params?.q) query.set("q", params.q);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiFetch<JobWithMatch[]>(`/matching/results${suffix}`);
  },
  getJobDetails: (jobId: string) =>
    apiFetch<JobWithMatch>(`/matching/jobs/${jobId}`),
  getWeights: () => apiFetch<MatchingWeights>("/matching/weights"),
  updateWeights: (weights: MatchingWeights) =>
    apiFetch<MatchingWeights>("/matching/weights", {
      method: "PUT",
      body: JSON.stringify(weights),
    }),
};

export interface TailoredDoc {
  id: string;
  doc_type: string;
  content_text: string;
  signed_download_url: string;
  llm_generated: boolean;
  created_at: string;
}

export interface ApplicationAnswerItem {
  id: string;
  field_name: string;
  question_label: string;
  answer_value: string;
  source: string;
  is_sensitive: boolean;
  needs_user_input: boolean;
}

export interface ApplicationLogItem {
  id: string;
  stage: string;
  level: string;
  message: string;
  created_at: string;
}

export interface ApplicationSummary {
  id: string;
  job_id: string;
  company_name: string;
  job_title: string;
  source_name: string;
  origin_platform: string;
  original_url: string;
  match_score: number | null;
  posted_at_ist: string | null;
  resume_version: string;
  status: string;
  application_method: string;
  eligibility_passed: boolean;
  blocker_reason: string;
  confirmation_ref: string;
  submitted_at: string | null;
  updated_at: string;
}

export interface ApplicationDetail {
  summary: ApplicationSummary;
  eligibility_reasons: string[];
  mapped_fields: Record<string, string>;
  tailored_resume: TailoredDoc | null;
  cover_letter: TailoredDoc | null;
  answers: ApplicationAnswerItem[];
  logs: ApplicationLogItem[];
}

export interface BatchPrepareResponse {
  prepared_count: number;
  skipped_cap: number;
  applications: ApplicationSummary[];
}

export const applicationsApi = {
  prepareForJob: (jobId: string, useLlm = false) =>
    apiFetch<ApplicationDetail>(`/applications/prepare/${jobId}`, {
      method: "POST",
      body: JSON.stringify({ use_llm: useLlm }),
    }),
  prepareShortlist: (minScore = 70, useLlm = false) =>
    apiFetch<BatchPrepareResponse>("/applications/prepare-shortlist", {
      method: "POST",
      body: JSON.stringify({ min_score: minScore, use_llm: useLlm }),
    }),
  listApplications: (params?: {
    status?: string;
    q?: string;
    sort_by?: string;
    sort_dir?: string;
  }) => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.q) query.set("q", params.q);
    if (params?.sort_by) query.set("sort_by", params.sort_by);
    if (params?.sort_dir) query.set("sort_dir", params.sort_dir);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiFetch<ApplicationSummary[]>(`/applications${suffix}`);
  },
  updateStatus: (
    applicationId: string,
    status: string,
    confirmationRef = "",
    notes = "",
  ) =>
    apiFetch<ApplicationDetail>(`/applications/${applicationId}/status`, {
      method: "PATCH",
      body: JSON.stringify({
        status,
        confirmation_ref: confirmationRef,
        notes,
      }),
    }),
  getHistory: () =>
    apiFetch<
      Array<{
        id: string;
        application_id: string;
        company_name: string;
        job_title: string;
        application_status: string;
        stage: string;
        level: string;
        message: string;
        created_at: string;
      }>
    >("/applications/history"),
  getDashboardMetrics: () =>
    apiFetch<{
      jobs_discovered_today: number;
      verified_fresh_jobs: number;
      strong_matches: number;
      applications_submitted: number;
      applications_confirmed: number;
      failed_applications: number;
      manual_actions_required: number;
      api_expenditure_today_usd: number;
      api_expenditure_month_usd: number;
    }>("/applications/dashboard-metrics"),
  downloadExport: async (
    format: "csv" | "xlsx",
    params?: { status?: string; q?: string },
  ) => {
    const query = new URLSearchParams({ format });
    if (params?.status) query.set("status", params.status);
    if (params?.q) query.set("q", params.q);
    const token = getStoredToken();
    const resp = await fetch(
      `${API_BASE_URL}/applications/export?${query.toString()}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      },
    );
    if (!resp.ok) {
      throw new ApiError(`Export failed (${resp.status})`, resp.status);
    }
    const blob = await resp.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `jobpilot_applications.${format}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
  getDetail: (applicationId: string) =>
    apiFetch<ApplicationDetail>(`/applications/${applicationId}`),
  updateAnswers: (
    applicationId: string,
    answers: Array<{ field_name: string; answer_value: string; save_to_vault?: boolean }>,
  ) =>
    apiFetch<ApplicationDetail>(`/applications/${applicationId}/answers`, {
      method: "PATCH",
      body: JSON.stringify({ answers }),
    }),
  getAutoApplyStatus: () =>
    apiFetch<{
      auto_apply_enabled: boolean;
      submitted_today: number;
      daily_limit: number;
      remaining_today: number;
    }>("/applications/auto-apply/status"),
  toggleAutoApply: (enabled: boolean) =>
    apiFetch<{
      auto_apply_enabled: boolean;
      submitted_today: number;
      daily_limit: number;
      remaining_today: number;
    }>("/applications/auto-apply/toggle", {
      method: "PATCH",
      body: JSON.stringify({ enabled }),
    }),
  submitSingle: (applicationId: string) =>
    apiFetch<ApplicationDetail>(`/applications/${applicationId}/submit`, {
      method: "POST",
    }),
  runAutoApplyBatch: () =>
    apiFetch<{
      processed_count: number;
      submitted_or_confirmed: number;
      manual_action_required: number;
      failed: number;
      applications: ApplicationSummary[];
    }>("/applications/auto-apply-batch", {
      method: "POST",
    }),
  markManualSubmitted: (
    applicationId: string,
    confirmationRef = "MANUAL-SUBMITTED",
    notes = "",
  ) =>
    apiFetch<ApplicationDetail>(
      `/applications/${applicationId}/mark-manual-submitted`,
      {
        method: "POST",
        body: JSON.stringify({ confirmation_ref: confirmationRef, notes }),
      },
    ),
};

export interface SystemSettings {
  auto_apply_enabled: boolean;
  emergency_cost_stop: boolean;
  max_results_per_search: number;
  max_ai_evals_per_search: number;
  max_tailored_resumes_per_search: number;
  daily_application_limit: number;
  daily_api_budget_usd: number;
  monthly_api_budget_usd: number;
  weight_skills: number;
  weight_experience: number;
  weight_responsibilities: number;
  weight_projects_domain: number;
  weight_preferences: number;
}

export interface ApiUsageSummary {
  daily_spend_usd: number;
  daily_budget_usd: number;
  monthly_spend_usd: number;
  monthly_budget_usd: number;
  emergency_cost_stop: boolean;
  by_provider: Array<{
    provider: string;
    requests: number;
    estimated_cost_usd: number;
  }>;
  recent_events: Array<{
    id: string;
    provider: string;
    operation: string;
    request_count: number;
    estimated_cost_usd: number;
    created_at: string;
  }>;
}

export interface SecurityPosture {
  app_env: string;
  single_user_email: string;
  password_hashing: string;
  storage_backend: string;
  s3_bucket_configured: boolean;
  mongodb_configured?: boolean;
  llm_provider: string;
  llm_key_configured: boolean;
  serper_configured: boolean;
  serpapi_configured: boolean;
  remotive_enabled: boolean;
  arbeitnow_enabled: boolean;
  remoteok_enabled?: boolean;
  jobicy_enabled?: boolean;
  himalayas_enabled?: boolean;
  themuse_enabled: boolean;
  jsearch_configured: boolean;
  adzuna_configured: boolean;
  greenhouse_key_configured: boolean;
  lever_key_configured: boolean;
  auth_rate_limit_attempts: number;
  auth_rate_limit_window_seconds: number;
  cors_origins: string[];
  recent_audit_events: Array<{
    id: string;
    stage: string;
    level: string;
    message: string;
    created_at: string;
  }>;
}

export const settingsApi = {
  getSettings: () => apiFetch<SystemSettings>("/settings"),
  updateSettings: (payload: SystemSettings) =>
    apiFetch<SystemSettings>("/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getUsage: () => apiFetch<ApiUsageSummary>("/settings/usage"),
};

export const securityApi = {
  getStatus: () => apiFetch<SecurityPosture>("/security/status"),
  mongoBackup: () =>
    apiFetch<{
      synced_at_utc: string;
      database: string;
      collection: string;
      has_candidate_vault: boolean;
      resumes_count: number;
      applications_count: number;
    }>("/security/mongo-backup", { method: "POST" }),
  mongoRestore: () =>
    apiFetch<{
      restored: boolean;
      synced_at_utc?: string;
      restored_resumes?: number;
      reason?: string;
    }>("/security/mongo-restore", { method: "POST" }),
  downloadBackup: async () => {
    const token = getStoredToken();
    const resp = await fetch(`${API_BASE_URL}/security/backup`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) {
      throw new ApiError(`Backup failed (${resp.status})`, resp.status);
    }
    const blob = await resp.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "jobpilot_backup.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
};
