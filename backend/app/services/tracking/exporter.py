"""CSV and Excel (.xlsx) application export helpers with formula-injection sanitization."""

import csv
from io import BytesIO, StringIO
from typing import Any

from openpyxl import Workbook

EXPORT_HEADERS = [
    "Company",
    "Job Title",
    "Match Score",
    "Source",
    "Origin Platform",
    "Posting Date (IST)",
    "Application Date (IST)",
    "Resume Version",
    "Submission Status",
    "Confirmation Reference",
    "Blocker / Notes",
    "Job URL",
]


def _safe_cell(value: Any) -> str:
    """Neutralize spreadsheet formula-injection prefixes (=, +, -, @, tab)."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def _row_values(item: dict[str, Any]) -> list[str]:
    return [
        _safe_cell(item.get("company_name")),
        _safe_cell(item.get("job_title")),
        "" if item.get("match_score") is None else f"{float(item['match_score']):.1f}",
        _safe_cell(item.get("source_name")),
        _safe_cell(item.get("origin_platform")),
        _safe_cell(item.get("posted_at_ist")),
        _safe_cell(item.get("submitted_at")),
        _safe_cell(item.get("resume_version")),
        _safe_cell(item.get("status")),
        _safe_cell(item.get("confirmation_ref")),
        _safe_cell(item.get("blocker_reason")),
        _safe_cell(item.get("original_url")),
    ]


def export_applications_csv(rows: list[dict[str, Any]]) -> bytes:
    """Serialize application tracker rows to UTF-8 CSV bytes."""
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPORT_HEADERS)
    for row in rows:
        writer.writerow(_row_values(row))
    return buf.getvalue().encode("utf-8-sig")


def export_applications_xlsx(rows: list[dict[str, Any]]) -> bytes:
    """Serialize application tracker rows to an Excel .xlsx workbook."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Applications"
    ws.append(EXPORT_HEADERS)
    for row in rows:
        ws.append(_row_values(row))

    out = BytesIO()
    wb.save(out)
    return out.getvalue()
