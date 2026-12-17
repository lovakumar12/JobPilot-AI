"""Tier 1 authorized ATS API submission clients (Greenhouse, Lever, Mock)."""

from base64 import b64encode
from dataclasses import dataclass, field
import re
from typing import Any
import uuid

import httpx

_GH_URL_RE = re.compile(r"greenhouse\.io/([^/]+)/jobs/(\d+)", re.IGNORECASE)
_LEVER_URL_RE = re.compile(r"lever\.co/([^/]+)/([A-Za-z0-9-]+)", re.IGNORECASE)


@dataclass
class SubmissionOutcome:
    """Standardized result returned by Tier 1 ATS APIs and Tier 2 Playwright filler."""

    status: str  # CONFIRMED | SUBMITTED | FAILED | MANUAL_ACTION_REQUIRED
    confirmation_ref: str = ""
    message: str = ""
    blocker_reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


class GreenhouseSubmitter:
    """Authorized Greenhouse Job Board API submitter."""

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self._client = client

    @staticmethod
    def parse_board_and_job(url: str) -> tuple[str, str] | None:
        match = _GH_URL_RE.search(url or "")
        if not match:
            return None
        return match.group(1), match.group(2)

    def submit(
        self,
        *,
        job_url: str,
        mapped_fields: dict[str, str],
        resume_filename: str,
        resume_bytes: bytes,
    ) -> SubmissionOutcome:
        parsed = self.parse_board_and_job(job_url)
        if not parsed:
            return SubmissionOutcome(
                status="MANUAL_ACTION_REQUIRED",
                blocker_reason="Could not extract Greenhouse board token and job ID from URL.",
            )
        if not self.api_key:
            return SubmissionOutcome(
                status="MANUAL_ACTION_REQUIRED",
                blocker_reason="GREENHOUSE_API_KEY is not configured for direct ATS API submission.",
            )

        board_token, job_id = parsed
        auth_token = b64encode(f"{self.api_key}:".encode("utf-8")).decode("ascii")
        headers = {"Authorization": f"Basic {auth_token}"}

        client = self._client or httpx.Client(timeout=20.0)
        close_after = self._client is None
        try:
            # 1. Inspect mandatory questions from Greenhouse board API
            q_url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{job_id}"
            q_resp = client.get(q_url, params={"questions": "true"})
            if q_resp.status_code >= 400:
                return SubmissionOutcome(
                    status="FAILED",
                    message=f"Failed to retrieve Greenhouse form questions ({q_resp.status_code}).",
                )
            questions = q_resp.json().get("questions") or []
            missing_req: list[str] = []
            for q in questions:
                if not q.get("required"):
                    continue
                label = str(q.get("label") or "")
                fields = q.get("fields") or []
                f_names = [str(f.get("name") or "") for f in fields]
                if not any(
                    mapped_fields.get(fn) or mapped_fields.get(label.lower())
                    for fn in f_names
                ):
                    if "resume" not in label.lower() and "first name" not in label.lower() and "last name" not in label.lower() and "email" not in label.lower():
                        missing_req.append(label)

            if missing_req:
                return SubmissionOutcome(
                    status="MANUAL_ACTION_REQUIRED",
                    blocker_reason=f"Missing required Greenhouse fields: {', '.join(missing_req)}.",
                )

            # 2. Submit application
            form_data = {
                "first_name": mapped_fields.get("first_name", ""),
                "last_name": mapped_fields.get("last_name", "") or mapped_fields.get("first_name", ""),
                "email": mapped_fields.get("email", ""),
                "phone": mapped_fields.get("phone", ""),
            }
            if mapped_fields.get("cover_letter"):
                form_data["cover_letter_text"] = mapped_fields["cover_letter"]

            files = {
                "resume": (resume_filename, resume_bytes, "application/pdf"),
            }
            post_resp = client.post(q_url, headers=headers, data=form_data, files=files)
            if post_resp.status_code not in (200, 201, 202):
                return SubmissionOutcome(
                    status="FAILED",
                    message=f"Greenhouse submission rejected ({post_resp.status_code}).",
                    details={"body": post_resp.text[:400]},
                )

            body = post_resp.json() if post_resp.content else {}
            conf_id = str(body.get("id") or body.get("application_id") or "").strip()
            if not conf_id:
                return SubmissionOutcome(
                    status="FAILED",
                    message="Greenhouse returned 2xx without a verified confirmation ID.",
                )

            return SubmissionOutcome(
                status="CONFIRMED",
                confirmation_ref=f"GH-{conf_id}",
                message="Submitted and confirmed via Greenhouse Job Board API.",
                details={"board": board_token, "job_id": job_id},
            )
        except httpx.HTTPError as exc:
            return SubmissionOutcome(
                status="FAILED",
                message=f"Greenhouse network error: {exc}",
            )
        finally:
            if close_after:
                client.close()


class LeverSubmitter:
    """Authorized Lever Postings API submitter."""

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self._client = client

    @staticmethod
    def parse_company_and_posting(url: str) -> tuple[str, str] | None:
        match = _LEVER_URL_RE.search(url or "")
        if not match:
            return None
        return match.group(1), match.group(2)

    def submit(
        self,
        *,
        job_url: str,
        mapped_fields: dict[str, str],
        resume_filename: str,
        resume_bytes: bytes,
    ) -> SubmissionOutcome:
        parsed = self.parse_company_and_posting(job_url)
        if not parsed:
            return SubmissionOutcome(
                status="MANUAL_ACTION_REQUIRED",
                blocker_reason="Could not extract Lever company slug and posting ID from URL.",
            )
        if not self.api_key:
            return SubmissionOutcome(
                status="MANUAL_ACTION_REQUIRED",
                blocker_reason="LEVER_API_KEY is not configured for direct ATS API submission.",
            )

        company, posting_id = parsed
        endpoint = f"https://api.lever.co/v0/postings/{company}/{posting_id}"

        client = self._client or httpx.Client(timeout=20.0)
        close_after = self._client is None
        try:
            form_data = {
                "name": mapped_fields.get("full_name", ""),
                "email": mapped_fields.get("email", ""),
                "phone": mapped_fields.get("phone", ""),
                "comments": mapped_fields.get("cover_letter", ""),
            }
            if mapped_fields.get("linkedin_url"):
                form_data["urls[LinkedIn]"] = mapped_fields["linkedin_url"]
            if mapped_fields.get("github_url"):
                form_data["urls[GitHub]"] = mapped_fields["github_url"]

            files = {
                "resume": (resume_filename, resume_bytes, "application/pdf"),
            }
            resp = client.post(endpoint, params={"key": self.api_key}, data=form_data, files=files)
            if resp.status_code not in (200, 201):
                return SubmissionOutcome(
                    status="FAILED",
                    message=f"Lever submission rejected ({resp.status_code}).",
                    details={"body": resp.text[:400]},
                )

            body = resp.json() if resp.content else {}
            app_id = str(body.get("applicationId") or body.get("id") or "").strip()
            if not app_id:
                return SubmissionOutcome(
                    status="FAILED",
                    message="Lever returned 2xx without a verified applicationId.",
                )

            return SubmissionOutcome(
                status="CONFIRMED",
                confirmation_ref=f"LEVER-{app_id}",
                message="Submitted and confirmed via Lever Postings API.",
                details={"company": company, "posting_id": posting_id},
            )
        except httpx.HTTPError as exc:
            return SubmissionOutcome(
                status="FAILED",
                message=f"Lever network error: {exc}",
            )
        finally:
            if close_after:
                client.close()


class MockATSSubmitter:
    """Dev/test ATS submitter used strictly for is_mock=True listings."""

    def submit(self, *, job_title: str, company_name: str) -> SubmissionOutcome:
        ref = f"MOCK-ATS-{uuid.uuid4().hex[:10].upper()}"
        return SubmissionOutcome(
            status="CONFIRMED",
            confirmation_ref=ref,
            message=f"[Mock] Simulated ATS submission for {job_title} at {company_name}.",
            details={"is_mock": True},
        )
