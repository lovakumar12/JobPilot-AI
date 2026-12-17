"""LangGraph Agent A: Job Discovery workflow."""

from datetime import UTC, datetime, timedelta
import hashlib
import json
from typing import Any, TypedDict
import uuid

from langgraph.graph import END, START, StateGraph
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models.jobs import JobListing, JobSearchRun
from app.models.system import ApiUsage, SystemSetting
from app.services.discovery import (
    DATE_VERIFIED,
    JobSearchQuery,
    NormalizedJobRecord,
    deduplicate_jobs,
    generate_title_variations,
    is_within_freshness_window,
    matches_hard_preferences,
    now_ist,
)
from app.services.discovery.adapters import JobSourceAdapter, get_active_adapters


class DiscoveryState(TypedDict, total=False):
    """Typed state passed through Agent A LangGraph nodes."""

    run_id: str
    query: JobSearchQuery
    force_refresh: bool
    title_variations: list[str]
    active_adapters: list[JobSourceAdapter]
    raw_records: list[NormalizedJobRecord]
    filtered_records: list[NormalizedJobRecord]
    deduplicated_records: list[NormalizedJobRecord]
    sources_queried: list[str]
    total_fetched: int
    total_deduplicated: int
    total_verified_fresh: int
    total_saved: int
    actual_cost_usd: float
    cache_hit: bool
    error_message: str


def compute_query_cache_key(query: JobSearchQuery) -> str:
    """Create a deterministic cache key for a discovery request."""
    payload = {
        "titles": sorted(t.lower() for t in query.titles),
        "min_exp": query.min_experience,
        "max_exp": query.max_experience,
        "locations": sorted(l.lower() for l in query.locations),
        "date_filter": query.date_filter,
        "custom_days": query.custom_days,
        "employment_types": sorted(e.lower() for e in query.employment_types),
        "target_count": query.target_count,
        "include_mock": query.include_mock,
        "include_unverified_dates": query.include_unverified_dates,
        "gh": sorted(query.greenhouse_boards),
        "lever": sorted(query.lever_companies),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def estimate_search_cost(
    settings: Settings,
    query: JobSearchQuery,
    adapters_override: list[JobSourceAdapter] | None = None,
) -> dict[str, Any]:
    """Compute pre-run API request and cost estimate without calling external APIs."""
    variations = generate_title_variations(query.titles)
    adapters = adapters_override if adapters_override is not None else get_active_adapters(settings, query)

    breakdown = []
    total_requests = 0
    total_cost = 0.0
    for adapter in adapters:
        reqs = adapter.estimate_request_count(query, len(variations))
        cost = adapter.estimate_cost_usd(query, len(variations))
        total_requests += reqs
        total_cost += cost
        breakdown.append(
            {
                "source_key": adapter.source_key,
                "display_name": adapter.display_name,
                "source_type": adapter.source_type,
                "estimated_requests": reqs,
                "estimated_cost_usd": cost,
            }
        )

    return {
        "title_variations": variations,
        "estimated_requests": total_requests,
        "estimated_cost_usd": round(total_cost, 4),
        "sources": breakdown,
    }


def _check_budget_allows(db: Session, settings: Settings, estimated_cost: float) -> tuple[bool, str]:
    """Ensure emergency stop and daily/monthly spending budgets are respected."""
    sys_setting = db.scalar(select(SystemSetting).limit(1))
    if sys_setting and sys_setting.emergency_cost_stop:
        return False, "Emergency cost stop is enabled in system settings."

    now_utc = datetime.now(UTC)
    day_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    daily_spend = db.scalar(
        select(func.coalesce(func.sum(ApiUsage.estimated_cost_usd), 0.0)).where(
            ApiUsage.created_at >= day_start
        )
    ) or 0.0
    monthly_spend = db.scalar(
        select(func.coalesce(func.sum(ApiUsage.estimated_cost_usd), 0.0)).where(
            ApiUsage.created_at >= month_start
        )
    ) or 0.0

    daily_cap = sys_setting.daily_api_budget_usd if sys_setting else settings.daily_api_budget_usd
    monthly_cap = sys_setting.monthly_api_budget_usd if sys_setting else settings.monthly_api_budget_usd

    if estimated_cost > 0 and (daily_spend + estimated_cost > daily_cap):
        return False, f"Estimated cost exceeds daily API budget (${daily_cap:.2f})."
    if estimated_cost > 0 and (monthly_spend + estimated_cost > monthly_cap):
        return False, f"Estimated cost exceeds monthly API budget (${monthly_cap:.2f})."
    return True, ""


def run_discovery_workflow(
    *,
    run_id: uuid.UUID,
    query: JobSearchQuery,
    settings: Settings,
    session_factory: sessionmaker[Session],
    force_refresh: bool = False,
    adapters_override: list[JobSourceAdapter] | None = None,
) -> None:
    """Execute the LangGraph Agent A discovery workflow for an existing JobSearchRun."""

    def _update_run(progress_pct: int, current_step: str, **fields: Any) -> None:
        with session_factory() as db:
            run = db.scalar(select(JobSearchRun).where(JobSearchRun.id == run_id))
            if run is None:
                return
            run.progress_pct = progress_pct
            run.current_step = current_step
            for k, v in fields.items():
                setattr(run, k, v)
            db.commit()

    def prepare_queries(state: DiscoveryState) -> DiscoveryState:
        q = state["query"]
        variations = generate_title_variations(q.titles)
        adapters = (
            adapters_override
            if adapters_override is not None
            else get_active_adapters(settings, q)
        )
        estimate = estimate_search_cost(settings, q, adapters_override=adapters)

        cache_key = compute_query_cache_key(q)
        with session_factory() as db:
            allowed, reason = _check_budget_allows(db, settings, estimate["estimated_cost_usd"])
            if not allowed:
                raise RuntimeError(reason)

            if not state.get("force_refresh", False) and settings.search_cache_ttl_minutes > 0:
                cutoff = datetime.now(UTC) - timedelta(minutes=settings.search_cache_ttl_minutes)
                cached = db.scalar(
                    select(JobSearchRun)
                    .where(
                        JobSearchRun.query_cache_key == cache_key,
                        JobSearchRun.status == "completed",
                        JobSearchRun.id != run_id,
                        JobSearchRun.completed_at >= cutoff,
                    )
                    .order_by(JobSearchRun.completed_at.desc())
                    .limit(1)
                )
                if cached is not None:
                    _update_run(
                        100,
                        "Returned cached discovery results",
                        status="completed",
                        title_variations_json=cached.title_variations_json,
                        sources_queried_json=cached.sources_queried_json,
                        total_fetched=cached.total_fetched,
                        total_deduplicated=cached.total_deduplicated,
                        total_verified_fresh=cached.total_verified_fresh,
                        total_saved=cached.total_saved,
                        actual_cost_usd=0.0,
                        completed_at=datetime.now(UTC),
                    )
                    return {
                        "title_variations": variations,
                        "active_adapters": [],
                        "cache_hit": True,
                    }

        _update_run(
            15,
            "Generated search variations & checked budget",
            status="running",
            started_at=datetime.now(UTC),
            title_variations_json=variations,
            estimated_cost_usd=estimate["estimated_cost_usd"],
        )
        return {
            "title_variations": variations,
            "active_adapters": adapters,
            "cache_hit": False,
        }

    def fetch_sources(state: DiscoveryState) -> DiscoveryState:
        if state.get("cache_hit"):
            return {}

        q = state["query"]
        variations = state["title_variations"]
        adapters = state["active_adapters"]
        capped_target = min(q.target_count, settings.max_results_per_search)

        raw_records: list[NormalizedJobRecord] = []
        sources_queried: list[str] = []
        actual_cost = 0.0

        with session_factory() as db:
            for adapter in adapters:
                try:
                    fetched, reqs = adapter.search(q, variations, max_results=capped_target)
                    raw_records.extend(fetched)
                    sources_queried.append(adapter.source_key)
                    cost = round(reqs * adapter.estimated_cost_per_request_usd, 4)
                    actual_cost += cost
                    db.add(
                        ApiUsage(
                            provider=adapter.source_key,
                            operation="job_discovery",
                            request_count=reqs,
                            estimated_cost_usd=cost,
                            metadata_json={"run_id": str(run_id), "fetched": len(fetched)},
                        )
                    )
                except Exception as exc:
                    db.add(
                        ApiUsage(
                            provider=adapter.source_key,
                            operation="job_discovery_error",
                            request_count=1,
                            estimated_cost_usd=0.0,
                            metadata_json={"run_id": str(run_id), "error": str(exc)[:300]},
                        )
                    )
            db.commit()

        _update_run(
            45,
            f"Fetched {len(raw_records)} raw listings from {len(sources_queried)} source(s)",
            sources_queried_json=sources_queried,
            total_fetched=len(raw_records),
            actual_cost_usd=round(actual_cost, 4),
        )
        return {
            "raw_records": raw_records,
            "sources_queried": sources_queried,
            "actual_cost_usd": round(actual_cost, 4),
        }

    def verify_dates_and_filter(state: DiscoveryState) -> DiscoveryState:
        if state.get("cache_hit"):
            return {}

        q = state["query"]
        ref_now = now_ist()
        filtered: list[NormalizedJobRecord] = []

        for rec in state.get("raw_records", []):
            if not matches_hard_preferences(rec, q):
                continue

            if rec.date_verification_status == DATE_VERIFIED:
                if not is_within_freshness_window(
                    rec.posted_at_ist,
                    date_filter=q.date_filter,
                    custom_days=q.custom_days,
                    reference_now_ist=ref_now,
                ):
                    continue
                filtered.append(rec)
            elif q.include_unverified_dates:
                filtered.append(rec)

        _update_run(75, f"Verified freshness & filters ({len(filtered)} candidates)")
        return {"filtered_records": filtered}

    def deduplicate_and_persist(state: DiscoveryState) -> DiscoveryState:
        if state.get("cache_hit"):
            return {}

        q = state["query"]
        capped_target = min(q.target_count, settings.max_results_per_search)
        deduped = deduplicate_jobs(state.get("filtered_records", []))[:capped_target]
        verified_fresh = sum(1 for r in deduped if r.date_verification_status == DATE_VERIFIED)

        saved_count = 0
        with session_factory() as db:
            for rec in deduped:
                existing = db.scalar(
                    select(JobListing)
                    .where(
                        (JobListing.dedup_fingerprint == rec.dedup_fingerprint)
                        | ((JobListing.source_name == rec.source_name) & (JobListing.external_job_id == rec.external_job_id))
                    )
                    .limit(1)
                )
                if existing is None:
                    db.add(
                        JobListing(
                            external_job_id=rec.external_job_id,
                            source_name=rec.source_name,
                            origin_platform=rec.origin_platform,
                            company_name=rec.company_name,
                            title=rec.title,
                            location=rec.location,
                            employment_type=rec.employment_type,
                            experience_req=rec.experience_req,
                            min_exp_years=rec.min_exp_years,
                            max_exp_years=rec.max_exp_years,
                            description=rec.description,
                            salary_text=rec.salary_text,
                            posted_at_ist=rec.posted_at_ist,
                            updated_at_ist=rec.updated_at_ist,
                            discovered_at=rec.discovered_at,
                            original_url=rec.original_url,
                            canonical_url=rec.canonical_url,
                            dedup_fingerprint=rec.dedup_fingerprint,
                            application_method=rec.application_method,
                            date_verification_status=rec.date_verification_status,
                            is_expired=rec.is_expired,
                            is_mock=rec.is_mock,
                            raw_payload_json=rec.raw_payload_json,
                        )
                    )
                    saved_count += 1
                else:
                    existing.posted_at_ist = rec.posted_at_ist or existing.posted_at_ist
                    existing.date_verification_status = (
                        DATE_VERIFIED
                        if rec.date_verification_status == DATE_VERIFIED
                        else existing.date_verification_status
                    )
                    existing.discovered_at = rec.discovered_at
                    existing.is_expired = rec.is_expired
            db.commit()

        _update_run(
            100,
            f"Completed: {len(deduped)} unique jobs ({verified_fresh} date-verified)",
            status="completed",
            total_deduplicated=len(deduped),
            total_verified_fresh=verified_fresh,
            total_saved=saved_count,
            completed_at=datetime.now(UTC),
        )
        return {
            "deduplicated_records": deduped,
            "total_deduplicated": len(deduped),
            "total_verified_fresh": verified_fresh,
            "total_saved": saved_count,
        }

    graph_builder = StateGraph(DiscoveryState)
    graph_builder.add_node("prepare_queries", prepare_queries)
    graph_builder.add_node("fetch_sources", fetch_sources)
    graph_builder.add_node("verify_dates_and_filter", verify_dates_and_filter)
    graph_builder.add_node("deduplicate_and_persist", deduplicate_and_persist)

    graph_builder.add_edge(START, "prepare_queries")
    graph_builder.add_edge("prepare_queries", "fetch_sources")
    graph_builder.add_edge("fetch_sources", "verify_dates_and_filter")
    graph_builder.add_edge("verify_dates_and_filter", "deduplicate_and_persist")
    graph_builder.add_edge("deduplicate_and_persist", END)

    compiled = graph_builder.compile()
    try:
        compiled.invoke({"run_id": str(run_id), "query": query, "force_refresh": force_refresh})
    except Exception as exc:
        _update_run(
            100,
            "Discovery run failed",
            status="failed",
            error_message=str(exc)[:1000],
            completed_at=datetime.now(UTC),
        )
