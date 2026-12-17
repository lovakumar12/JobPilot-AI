"""Unit tests for Tier 1 Greenhouse and Lever authorized ATS submitters."""

import httpx

from app.services.apply import GreenhouseSubmitter, LeverSubmitter


def test_greenhouse_submitter_success_missing_question_and_error() -> None:
    def ok_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "questions": [
                        {"label": "First Name", "required": True, "fields": [{"name": "first_name"}]},
                        {"label": "Email", "required": True, "fields": [{"name": "email"}]},
                    ]
                },
            )
        return httpx.Response(201, json={"id": "998877"})

    submitter = GreenhouseSubmitter("gh-key", client=httpx.Client(transport=httpx.MockTransport(ok_handler)))
    res = submitter.submit(
        job_url="https://boards.greenhouse.io/acme/jobs/12345",
        mapped_fields={
            "first_name": "Priya",
            "last_name": "Nair",
            "email": "priya@example.com",
            "phone": "9999911111",
        },
        resume_filename="priya.pdf",
        resume_bytes=b"%PDF-1.4\n",
    )
    assert res.status == "CONFIRMED"
    assert res.confirmation_ref == "GH-998877"

    # Error response never marks submitted
    def err_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"questions": []})
        return httpx.Response(422, json={"error": "invalid"})

    err_sub = GreenhouseSubmitter("gh-key", client=httpx.Client(transport=httpx.MockTransport(err_handler)))
    err_res = err_sub.submit(
        job_url="https://boards.greenhouse.io/acme/jobs/12345",
        mapped_fields={"first_name": "Priya", "email": "priya@example.com"},
        resume_filename="priya.pdf",
        resume_bytes=b"%PDF-1.4\n",
    )
    assert err_res.status == "FAILED"
    assert err_res.confirmation_ref == ""

    # Missing required custom question routes to MANUAL_ACTION_REQUIRED
    def req_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "questions": [
                    {"label": "Portfolio Password", "required": True, "fields": [{"name": "portfolio_pw"}]}
                ]
            },
        )

    req_sub = GreenhouseSubmitter("gh-key", client=httpx.Client(transport=httpx.MockTransport(req_handler)))
    req_res = req_sub.submit(
        job_url="https://boards.greenhouse.io/acme/jobs/12345",
        mapped_fields={"first_name": "Priya", "email": "priya@example.com"},
        resume_filename="priya.pdf",
        resume_bytes=b"%PDF-1.4\n",
    )
    assert req_res.status == "MANUAL_ACTION_REQUIRED"


def test_lever_submitter_success_and_error() -> None:
    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(201, json={"ok": True, "applicationId": "lv-abc-123"})

    sub = LeverSubmitter("lever-key", client=httpx.Client(transport=httpx.MockTransport(ok_handler)))
    res = sub.submit(
        job_url="https://jobs.lever.co/beta/1111-2222",
        mapped_fields={
            "full_name": "Priya Nair",
            "email": "priya@example.com",
            "phone": "9999911111",
            "linkedin_url": "https://linkedin.com/in/priya",
        },
        resume_filename="priya.pdf",
        resume_bytes=b"%PDF-1.4\n",
    )
    assert res.status == "CONFIRMED"
    assert res.confirmation_ref == "LEVER-lv-abc-123"

    def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server error")

    fail_sub = LeverSubmitter("lever-key", client=httpx.Client(transport=httpx.MockTransport(fail_handler)))
    fail_res = fail_sub.submit(
        job_url="https://jobs.lever.co/beta/1111-2222",
        mapped_fields={"full_name": "Priya Nair", "email": "priya@example.com"},
        resume_filename="priya.pdf",
        resume_bytes=b"%PDF-1.4\n",
    )
    assert fail_res.status == "FAILED"
