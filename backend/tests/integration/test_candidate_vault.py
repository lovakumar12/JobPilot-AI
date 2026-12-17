"""Integration tests for Candidate Vault & Resume Management endpoints."""

from fastapi.testclient import TestClient

from tests.conftest import TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD


def _build_minimal_pdf(text_lines: list[str]) -> bytes:
    """Construct a minimal valid PDF byte payload containing extractable text."""
    stream_ops = ["BT", "/F1 12 Tf", "72 720 Td"]
    for idx, line in enumerate(text_lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx > 0:
            stream_ops.append("0 -16 Td")
        stream_ops.append(f"({escaped}) Tj")
    stream_ops.append("ET")
    stream_data = "\n".join(stream_ops).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
        + stream_data
        + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(pdf)


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_candidate_vault_upload_verify_preview_and_version_switch(client: TestClient) -> None:
    headers = _auth_headers(client)

    initial = client.get("/api/v1/candidate/vault", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["profile"] is None

    pdf_v1 = _build_minimal_pdf(
        [
            "Priya Nair",
            "priya.nair@example.com",
            "3.5 years of experience in AI Engineering",
            "Skills: Python, FastAPI, PyTorch, LangGraph, PostgreSQL",
        ]
    )
    upload_1 = client.post(
        "/api/v1/candidate/resumes",
        headers=headers,
        files={"file": ("priya_ai_v1.pdf", pdf_v1, "application/pdf")},
        data={"version_label": "AI Engineer v1", "set_active": "true"},
    )
    assert upload_1.status_code == 201
    vault_1 = upload_1.json()
    assert vault_1["profile"]["full_name"] == "Priya Nair"
    assert vault_1["profile"]["email"] == "priya.nair@example.com"
    assert vault_1["profile"]["years_of_experience"] == 3.5
    assert vault_1["profile"]["is_verified"] is False
    assert len(vault_1["resumes"]) == 1
    assert vault_1["resumes"][0]["is_active"] is True
    assert any(s["skill_name"] == "PyTorch" for s in vault_1["skills"])
    resume_1_id = vault_1["resumes"][0]["id"]

    # Preview via signed URL
    preview_resp = client.get(f"/api/v1/candidate/resumes/{resume_1_id}/preview-url", headers=headers)
    assert preview_resp.status_code == 200
    signed_path = preview_resp.json()["url"]
    download_resp = client.get(signed_path)
    assert download_resp.status_code == 200
    assert download_resp.headers["content-type"] == "application/pdf"
    assert download_resp.content.startswith(b"%PDF-1.4")

    # Tampered signature rejected
    tampered = signed_path[:-4] + "0000"
    assert client.get(tampered).status_code == 403

    # Upload second version and switch active back to v1
    pdf_v2 = _build_minimal_pdf(["Priya Nair", "Python, Docker, AWS"])
    upload_2 = client.post(
        "/api/v1/candidate/resumes",
        headers=headers,
        files={"file": ("priya_ai_v2.pdf", pdf_v2, "application/pdf")},
        data={"version_label": "AI Engineer v2", "set_active": "true"},
    )
    assert upload_2.status_code == 201
    assert len(upload_2.json()["resumes"]) == 2
    resume_2_id = next(r["id"] for r in upload_2.json()["resumes"] if r["version_label"] == "AI Engineer v2")

    activated = client.patch(f"/api/v1/candidate/resumes/{resume_1_id}/activate", headers=headers)
    assert activated.status_code == 200
    active_ids = [r["id"] for r in activated.json()["resumes"] if r["is_active"]]
    assert active_ids == [resume_1_id]

    # Verify Candidate Vault with one-time declarations and default cover letter
    verify_resp = client.put(
        "/api/v1/candidate/vault",
        headers=headers,
        json={
            "full_name": "Priya Nair",
            "email": "priya.nair@example.com",
            "phone": "+91 99999 11111",
            "location": "Bengaluru, India",
            "years_of_experience": 4.0,
            "headline": "GenAI & LLM Engineer",
            "summary": "Experienced AI Engineer specializing in Python and LangGraph.",
            "linkedin_url": "https://linkedin.com/in/priyanair",
            "github_url": "https://github.com/priyanair",
            "portfolio_url": "",
            "default_cover_letter": "Dear Hiring Team, I am excited to apply for this AI role.",
            "work_authorization": "Authorized to work in India",
            "notice_period": "30 days",
            "expected_salary_text": "24 LPA",
            "willing_to_relocate": True,
            "common_answers_json": {"Why AI?": "Built production RAG systems."},
            "skills": [
                {"skill_name": "Python", "category": "language"},
                {"skill_name": "LangGraph", "category": "ml_ai"},
            ],
            "is_verified": True,
        },
    )
    assert verify_resp.status_code == 200
    verified = verify_resp.json()
    assert verified["profile"]["is_verified"] is True
    assert verified["profile"]["years_of_experience"] == 4.0
    assert verified["profile"]["notice_period"] == "30 days"
    assert verified["profile"]["willing_to_relocate"] is True

    # Delete non-active v2 resume
    delete_resp = client.delete(f"/api/v1/candidate/resumes/{resume_2_id}", headers=headers)
    assert delete_resp.status_code == 204
