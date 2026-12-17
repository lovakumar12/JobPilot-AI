"""Asia/Kolkata posting-date parsing and strict freshness verification."""

from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
import re
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

DATE_VERIFIED = "DATE_VERIFIED"
DATE_UNVERIFIED = "DATE_UNVERIFIED"

# Vague phrases explicitly disallowed from being treated as exact publication dates.
_VAGUE_PHRASES = (
    "recently",
    "few days ago",
    "a few days",
    "days ago",
    "weeks ago",
    "months ago",
    "30+ days",
    "more than 30",
    "ongoing",
    "active",
    "just updated",
    "this week",
    "this month",
    "a while ago",
)

_EXACT_RELATIVE_HOURS_RE = re.compile(r"^(\d+)\s*(?:hours?|hrs?)\s+ago$", re.IGNORECASE)
_EXACT_RELATIVE_MINS_RE = re.compile(r"^(\d+)\s*(?:minutes?|mins?)\s+ago$", re.IGNORECASE)
_EXACT_RELATIVE_DAYS_RE = re.compile(r"^(\d+)\s*(?:days?)\s+ago$", re.IGNORECASE)


def now_ist() -> datetime:
    """Return current timezone-aware datetime in Asia/Kolkata."""
    return datetime.now(IST)


def to_ist(dt: datetime) -> datetime:
    """Convert any datetime (naive treated as UTC) into Asia/Kolkata."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(IST)


def parse_publication_date_ist(
    raw_value: str | int | float | datetime | None,
    reference_now_ist: datetime | None = None,
) -> tuple[datetime | None, str]:
    """Parse an original publication timestamp into Asia/Kolkata and return (dt, status).

    Returns (None, DATE_UNVERIFIED) when the date is missing, unparseable, or a vague phrase.
    """
    if raw_value is None:
        return None, DATE_UNVERIFIED

    ref_now = reference_now_ist or now_ist()

    if isinstance(raw_value, datetime):
        return to_ist(raw_value), DATE_VERIFIED

    if isinstance(raw_value, (int, float)):
        ts = float(raw_value)
        if ts > 1e12:
            ts /= 1000.0
        if ts <= 0:
            return None, DATE_UNVERIFIED
        return datetime.fromtimestamp(ts, tz=IST), DATE_VERIFIED

    text = str(raw_value).strip()
    if not text:
        return None, DATE_UNVERIFIED

    lowered = text.lower()
    if any(phrase in lowered for phrase in _VAGUE_PHRASES) and not _EXACT_RELATIVE_DAYS_RE.match(lowered):
        return None, DATE_UNVERIFIED

    if lowered == "today" or lowered == "just posted":
        return ref_now, DATE_VERIFIED
    if lowered == "yesterday":
        return ref_now - timedelta(days=1), DATE_VERIFIED

    if mins_match := _EXACT_RELATIVE_MINS_RE.match(lowered):
        return ref_now - timedelta(minutes=int(mins_match.group(1))), DATE_VERIFIED
    if hours_match := _EXACT_RELATIVE_HOURS_RE.match(lowered):
        return ref_now - timedelta(hours=int(hours_match.group(1))), DATE_VERIFIED
    if days_match := _EXACT_RELATIVE_DAYS_RE.match(lowered):
        days = int(days_match.group(1))
        if days > 30:
            return None, DATE_UNVERIFIED
        return ref_now - timedelta(days=days), DATE_VERIFIED

    # ISO-8601 (handling trailing Z)
    iso_candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed_iso = datetime.fromisoformat(iso_candidate)
        return to_ist(parsed_iso), DATE_VERIFIED
    except ValueError:
        pass

    # RFC-2822 / HTTP-date
    try:
        parsed_rfc = parsedate_to_datetime(text)
        return to_ist(parsed_rfc), DATE_VERIFIED
    except (TypeError, ValueError):
        pass

    return None, DATE_UNVERIFIED


def is_within_freshness_window(
    posted_at_ist: datetime | None,
    date_filter: str,
    custom_days: int | None = None,
    reference_now_ist: datetime | None = None,
) -> bool:
    """Evaluate calendar-date freshness in Asia/Kolkata."""
    if posted_at_ist is None:
        return False

    ref_date = (reference_now_ist or now_ist()).date()
    posted_date = to_ist(posted_at_ist).date()

    if date_filter == "today":
        return posted_date == ref_date
    if date_filter == "yesterday":
        return posted_date == (ref_date - timedelta(days=1))
    if date_filter == "last_3_days":
        return (ref_date - timedelta(days=2)) <= posted_date <= ref_date
    if date_filter == "custom":
        days = max(1, custom_days or 7)
        return (ref_date - timedelta(days=days - 1)) <= posted_date <= ref_date

    return True
