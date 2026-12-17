import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

function renderApp() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>,
  );
}

function mockBackendFetch() {
  let vaultState = {
    profile: null as null | Record<string, unknown>,
    skills: [] as Array<Record<string, unknown>>,
    resumes: [] as Array<Record<string, unknown>>,
  };

  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";

    if (url.endsWith("/auth/login")) {
      return new Response(
        JSON.stringify({
          access_token: "test-jwt-token",
          token_type: "bearer",
          expires_in: 43200,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/auth/me")) {
      return new Response(
        JSON.stringify({
          email: "candidate@example.com",
          role: "owner",
          app_env: "test",
          auto_apply_enabled: false,
          daily_application_limit: 10,
          max_results_per_search: 100,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/health")) {
      return new Response(
        JSON.stringify({
          status: "ok",
          service: "JobPilot AI",
          version: "0.1.0",
          environment: "test",
          timestamp: new Date().toISOString(),
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/health/ready")) {
      return new Response(
        JSON.stringify({
          status: "ready",
          database: "connected",
          timestamp: new Date().toISOString(),
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/candidate/vault") && method === "GET") {
      return new Response(JSON.stringify(vaultState), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.endsWith("/candidate/vault") && method === "PUT") {
      const payload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      vaultState = {
        ...vaultState,
        profile: {
          id: "prof-1",
          ...payload,
          is_verified: true,
          verified_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
        skills: (payload.skills as Array<Record<string, unknown>>) ?? [],
      };
      return new Response(JSON.stringify(vaultState), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.endsWith("/search/sources")) {
      return new Response(
        JSON.stringify([
          {
            source_key: "mock",
            display_name: "Mock Development Jobs",
            source_type: "mock",
            configured: true,
            supports_auto_apply: true,
            estimated_cost_per_request_usd: 0,
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/search/preferences") && method === "GET") {
      return new Response(
        JSON.stringify({
          id: "pref-1",
          name: "Default Search",
          titles: ["AI Engineer", "GenAI Engineer"],
          min_experience: 1,
          max_experience: 5,
          locations: ["Bengaluru", "Remote"],
          date_filter: "last_3_days",
          custom_days: null,
          employment_types: ["Full-time"],
          min_salary: null,
          target_count: 50,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/search/preferences") && method === "PUT") {
      return new Response(init?.body ?? "{}", {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.endsWith("/search/estimate")) {
      return new Response(
        JSON.stringify({
          title_variations: ["AI Engineer", "GenAI Engineer"],
          estimated_requests: 1,
          estimated_cost_usd: 0,
          sources: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/search/runs") && method === "POST") {
      return new Response(
        JSON.stringify({
          id: "run-1",
          status: "completed",
          title_variations_json: ["AI Engineer", "GenAI Engineer"],
          sources_queried_json: ["mock"],
          total_fetched: 5,
          total_deduplicated: 4,
          total_verified_fresh: 3,
          total_saved: 4,
          estimated_cost_usd: 0,
          actual_cost_usd: 0,
          progress_pct: 100,
          current_step: "Completed: 4 unique jobs (3 date-verified)",
          error_message: "",
          created_at: new Date().toISOString(),
          started_at: new Date().toISOString(),
          completed_at: new Date().toISOString(),
        }),
        { status: 201, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/search/runs/run-1")) {
      return new Response(
        JSON.stringify({
          id: "run-1",
          status: "completed",
          title_variations_json: ["AI Engineer", "GenAI Engineer"],
          sources_queried_json: ["mock"],
          total_fetched: 5,
          total_deduplicated: 4,
          total_verified_fresh: 3,
          total_saved: 4,
          estimated_cost_usd: 0,
          actual_cost_usd: 0,
          progress_pct: 100,
          current_step: "Completed: 4 unique jobs (3 date-verified)",
          error_message: "",
          created_at: new Date().toISOString(),
          started_at: new Date().toISOString(),
          completed_at: new Date().toISOString(),
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.includes("/search/jobs")) {
      return new Response(
        JSON.stringify([
          {
            id: "job-1",
            external_job_id: "mock-gh-101",
            source_name: "mock",
            origin_platform: "Greenhouse",
            company_name: "Sarvam Vector Labs",
            title: "AI Engineer",
            location: "Bengaluru, India",
            employment_type: "Full-time",
            experience_req: "2-5 years",
            min_exp_years: 2,
            max_exp_years: 5,
            description: "Build production LLM and RAG pipelines.",
            salary_text: "INR 22-32 LPA",
            posted_at_ist: new Date().toISOString(),
            discovered_at: new Date().toISOString(),
            original_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
            canonical_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
            application_method: "ats_api",
            date_verification_status: "DATE_VERIFIED",
            is_expired: false,
            is_mock: true,
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/matching/run") && method === "POST") {
      return new Response(
        JSON.stringify({
          evaluated_count: 1,
          excellent_count: 1,
          good_count: 0,
          possible_count: 0,
          excluded_count: 0,
          llm_calls_used: 0,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.includes("/matching/results")) {
      return new Response(
        JSON.stringify([
          {
            job: {
              id: "job-1",
              external_job_id: "mock-gh-101",
              source_name: "mock",
              origin_platform: "Greenhouse",
              company_name: "Sarvam Vector Labs",
              title: "AI Engineer",
              location: "Bengaluru, India",
              employment_type: "Full-time",
              experience_req: "2-5 years",
              min_exp_years: 2,
              max_exp_years: 5,
              description: "Build production LLM and RAG pipelines.",
              salary_text: "INR 22-32 LPA",
              posted_at_ist: new Date().toISOString(),
              discovered_at: new Date().toISOString(),
              original_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
              canonical_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
              application_method: "ats_api",
              date_verification_status: "DATE_VERIFIED",
              is_expired: false,
              is_mock: true,
            },
            match: {
              id: "match-1",
              job_id: "job-1",
              hard_filter_passed: true,
              hard_filter_reasons: [],
              skills_score: 90,
              experience_score: 100,
              responsibilities_score: 80,
              projects_domain_score: 85,
              preferences_score: 100,
              total_score: 90.5,
              category: "Excellent",
              matched_skills: ["Python", "RAG", "LLMs"],
              missing_skills: ["Kubernetes"],
              explanation: "Compatibility score 90.5/100 (Excellent).",
              llm_enriched: false,
              updated_at: new Date().toISOString(),
            },
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/matching/jobs/job-1")) {
      return new Response(
        JSON.stringify({
          job: {
            id: "job-1",
            external_job_id: "mock-gh-101",
            source_name: "mock",
            origin_platform: "Greenhouse",
            company_name: "Sarvam Vector Labs",
            title: "AI Engineer",
            location: "Bengaluru, India",
            employment_type: "Full-time",
            experience_req: "2-5 years",
            min_exp_years: 2,
            max_exp_years: 5,
            description: "Build production LLM and RAG pipelines.",
            salary_text: "INR 22-32 LPA",
            posted_at_ist: new Date().toISOString(),
            discovered_at: new Date().toISOString(),
            original_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
            canonical_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
            application_method: "ats_api",
            date_verification_status: "DATE_VERIFIED",
            is_expired: false,
            is_mock: true,
          },
          match: {
            id: "match-1",
            job_id: "job-1",
            hard_filter_passed: true,
            hard_filter_reasons: [],
            skills_score: 90,
            experience_score: 100,
            responsibilities_score: 80,
            projects_domain_score: 85,
            preferences_score: 100,
            total_score: 90.5,
            category: "Excellent",
            matched_skills: ["Python", "RAG", "LLMs"],
            missing_skills: ["Kubernetes"],
            explanation: "Compatibility score 90.5/100 (Excellent).",
            llm_enriched: false,
            updated_at: new Date().toISOString(),
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/applications/prepare/job-1") && method === "POST") {
      return new Response(
        JSON.stringify({
          summary: {
            id: "app-1",
            job_id: "job-1",
            company_name: "Sarvam Vector Labs",
            job_title: "AI Engineer",
            origin_platform: "Greenhouse",
            original_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
            match_score: 90.5,
            status: "PREPARED",
            application_method: "ats_api",
            eligibility_passed: false,
            blocker_reason: "",
            confirmation_ref: "",
            submitted_at: null,
            updated_at: new Date().toISOString(),
          },
          eligibility_reasons: ["Auto-apply is currently paused."],
          mapped_fields: { full_name: "Aarav Sharma" },
          tailored_resume: {
            id: "doc-1",
            doc_type: "tailored_resume",
            content_text: "Aarav Sharma Tailored Resume",
            signed_download_url: "/api/v1/candidate/resumes/local-download?key=r.pdf",
            llm_generated: false,
            created_at: new Date().toISOString(),
          },
          cover_letter: {
            id: "doc-2",
            doc_type: "cover_letter",
            content_text: "Dear Sarvam Vector Labs Hiring Team...",
            signed_download_url: "/api/v1/candidate/resumes/local-download?key=c.pdf",
            llm_generated: false,
            created_at: new Date().toISOString(),
          },
          answers: [],
          logs: [],
        }),
        { status: 201, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/applications/dashboard-metrics")) {
      return new Response(
        JSON.stringify({
          jobs_discovered_today: 5,
          verified_fresh_jobs: 4,
          strong_matches: 2,
          applications_submitted: 1,
          applications_confirmed: 1,
          failed_applications: 0,
          manual_actions_required: 0,
          api_expenditure_today_usd: 0.0,
          api_expenditure_month_usd: 0.0,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/applications/history")) {
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.endsWith("/settings/usage")) {
      return new Response(
        JSON.stringify({
          daily_spend_usd: 0.0,
          daily_budget_usd: 1.5,
          monthly_spend_usd: 0.0,
          monthly_budget_usd: 10.0,
          emergency_cost_stop: false,
          by_provider: [],
          recent_events: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/settings")) {
      return new Response(
        JSON.stringify({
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
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/security/status")) {
      return new Response(
        JSON.stringify({
          app_env: "test",
          single_user_email: "candidate@example.com",
          password_hashing: "Argon2id",
          storage_backend: "local",
          s3_bucket_configured: false,
          llm_provider: "mock",
          llm_key_configured: false,
          serper_configured: false,
          serpapi_configured: false,
          remotive_enabled: true,
          arbeitnow_enabled: true,
          themuse_enabled: true,
          jsearch_configured: false,
          adzuna_configured: false,
          greenhouse_key_configured: false,
          lever_key_configured: false,
          auth_rate_limit_attempts: 5,
          auth_rate_limit_window_seconds: 60,
          cors_origins: ["http://localhost:5173"],
          recent_audit_events: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/applications/auto-apply/status")) {
      return new Response(
        JSON.stringify({
          auto_apply_enabled: false,
          submitted_today: 0,
          daily_limit: 10,
          remaining_today: 10,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/applications/auto-apply/toggle") && method === "PATCH") {
      return new Response(
        JSON.stringify({
          auto_apply_enabled: true,
          submitted_today: 0,
          daily_limit: 10,
          remaining_today: 10,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.endsWith("/applications/auto-apply-batch") && method === "POST") {
      return new Response(
        JSON.stringify({
          processed_count: 1,
          submitted_or_confirmed: 1,
          manual_action_required: 0,
          failed: 0,
          applications: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    if (url.includes("/applications")) {
      return new Response(
        JSON.stringify([
          {
            id: "app-1",
            job_id: "job-1",
            company_name: "Sarvam Vector Labs",
            job_title: "AI Engineer",
            origin_platform: "Greenhouse",
            original_url: "https://boards.greenhouse.io/sarvamvector/jobs/101",
            match_score: 90.5,
            status: "PREPARED",
            application_method: "ats_api",
            eligibility_passed: false,
            blocker_reason: "",
            confirmation_ref: "",
            submitted_at: null,
            updated_at: new Date().toISOString(),
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    return new Response("Not Found", { status: 404 });
  });
}

describe("JobPilot AI Phase 1 & Phase 2 UI", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders login screen when unauthenticated", () => {
    renderApp();
    expect(screen.getByRole("heading", { name: "JobPilot AI" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email Address")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });

  it("signs in, displays dashboard, and verifies Candidate Vault", async () => {
    vi.stubGlobal("fetch", mockBackendFetch());

    renderApp();
    fireEvent.change(screen.getByLabelText("Email Address"), {
      target: { value: "candidate@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "ValidPassword123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "JobPilot AI Dashboard" }),
      ).toBeInTheDocument();
    });

    expect(await screen.findByText("Online")).toBeInTheDocument();
    expect(await screen.findByText("Connected")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Open Resume & Vault/i }));
    expect(
      await screen.findByRole("heading", { name: /Resume & Candidate Vault/i }),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Full Name"), {
      target: { value: "Aarav Sharma" },
    });
    fireEvent.change(screen.getByLabelText("Application Email"), {
      target: { value: "aarav@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Years of Experience"), {
      target: { value: "4" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save & Verify Vault/i }));

    expect(await screen.findByText("Vault Verified")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "New Job Search" })[0]);
    expect(
      await screen.findByRole("heading", { name: "New Job Search" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Estimate API Cost/i }));
    expect(await screen.findByText(/Pre-run Estimate:/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Start Job Discovery/i }));
    expect(
      await screen.findByText(/Completed: 4 unique jobs/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /View Discovered Jobs/i }));
    expect(
      await screen.findByRole("heading", { name: "Search Results" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Sarvam Vector Labs ·")).toBeInTheDocument();
    expect(screen.getByText("Mock Dev Data")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Evaluate Matches/i }));
    expect(
      await screen.findByText(/Evaluated 1 job\(s\): 1 Excellent/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /View Match Details/i }));
    expect(
      await screen.findByRole("heading", { name: /Resume Compatibility Breakdown/i }),
    ).toBeInTheDocument();
    expect(screen.getByText("Kubernetes")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /Prepare Application Packet/i }),
    );
    expect(
      await screen.findByRole("heading", { name: /Prepared Application Packet/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Dear Sarvam Vector Labs Hiring Team/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Application Tracker" })[0]);
    expect(
      await screen.findByRole("heading", {
        name: /Application Tracker & Auto-Apply/i,
      }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(/AI Engineer — Sarvam Vector Labs/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Enable Auto-Apply/i }));
    expect(
      await screen.findByText(/Auto-Apply is Enabled/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Run Auto-Apply Batch/i }));
    expect(
      await screen.findByText(/Auto-Apply run finished: 1 submitted\/confirmed/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "API & Cost Usage" }));
    expect(
      await screen.findByRole("heading", { name: /API & Cost Usage/i }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Security" }));
    expect(
      await screen.findByRole("heading", { name: /Security & Backups/i }),
    ).toBeInTheDocument();

    // Verify mobile navigation drawer opens and exposes all pages
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    expect(
      screen.getAllByRole("button", { name: "Settings" }).length,
    ).toBeGreaterThanOrEqual(2);
  });
});
