"""Unit tests for CSV and Excel (.xlsx) application exports and sanitization."""

from io import BytesIO

from openpyxl import load_workbook

from app.services.tracking import export_applications_csv, export_applications_xlsx


def test_csv_and_xlsx_export_sanitizes_formula_injection() -> None:
    rows = [
        {
            "company_name": "=HYPERLINK(\"http://evil\", \"Click\")",
            "job_title": "AI Engineer",
            "match_score": 88.5,
            "source_name": "greenhouse",
            "origin_platform": "Greenhouse",
            "posted_at_ist": "2026-12-16T10:00:00+05:30",
            "submitted_at": "2026-12-16T11:00:00+05:30",
            "resume_version": "v1",
            "status": "CONFIRMED",
            "confirmation_ref": "GH-101",
            "blocker_reason": "",
            "original_url": "https://boards.greenhouse.io/acme/jobs/1",
        }
    ]

    csv_bytes = export_applications_csv(rows)
    csv_text = csv_bytes.decode("utf-8-sig")
    assert "'=HYPERLINK" in csv_text
    assert "CONFIRMED" in csv_text

    xlsx_bytes = export_applications_xlsx(rows)
    assert xlsx_bytes[:2] == b"PK"  # Valid ZIP/OOXML header
    wb = load_workbook(BytesIO(xlsx_bytes))
    ws = wb["Applications"]
    assert ws["A1"].value == "Company"
    assert ws["A2"].value.startswith("'=")
    assert ws["I2"].value == "CONFIRMED"
