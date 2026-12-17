"""Runtime safety settings, matching weights, budgets, and API cost usage routes."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user_email, get_db_session
from app.core.config import Settings
from app.models.system import ApiUsage, SystemSetting
from app.schemas.system import (
    ApiUsageRecordResponse,
    ApiUsageSummaryResponse,
    ProviderUsageBreakdown,
    SystemSettingsPayload,
)

router = APIRouter(prefix="/settings", tags=["settings"])


def _get_or_create_settings(db: Session, settings: Settings) -> SystemSetting:
    row = db.scalar(select(SystemSetting).limit(1))
    if row is None:
        row = SystemSetting(
            setting_key="default",
            auto_apply_enabled=settings.auto_apply_enabled,
            emergency_cost_stop=False,
            max_results_per_search=settings.max_results_per_search,
            max_ai_evals_per_search=settings.max_ai_evals_per_search,
            max_tailored_resumes_per_search=settings.max_tailored_resumes_per_search,
            daily_application_limit=settings.daily_application_limit,
            daily_api_budget_usd=settings.daily_api_budget_usd,
            monthly_api_budget_usd=settings.monthly_api_budget_usd,
        )
        db.add(row)
        try:
            db.commit()
            db.refresh(row)
        except IntegrityError:
            db.rollback()
            row = db.scalar(select(SystemSetting).limit(1))
            assert row is not None
    return row


@router.get("", response_model=SystemSettingsPayload)
def read_system_settings(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SystemSettingsPayload:
    """Return active runtime limits, weights, budgets, and kill switches."""
    row = _get_or_create_settings(db, settings)
    return SystemSettingsPayload(
        auto_apply_enabled=row.auto_apply_enabled,
        emergency_cost_stop=row.emergency_cost_stop,
        max_results_per_search=row.max_results_per_search,
        max_ai_evals_per_search=row.max_ai_evals_per_search,
        max_tailored_resumes_per_search=row.max_tailored_resumes_per_search,
        daily_application_limit=row.daily_application_limit,
        daily_api_budget_usd=row.daily_api_budget_usd,
        monthly_api_budget_usd=row.monthly_api_budget_usd,
        weight_skills=row.weight_skills,
        weight_experience=row.weight_experience,
        weight_responsibilities=row.weight_responsibilities,
        weight_projects_domain=row.weight_projects_domain,
        weight_preferences=row.weight_preferences,
    )


@router.put("", response_model=SystemSettingsPayload)
def update_system_settings(
    payload: SystemSettingsPayload,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SystemSettingsPayload:
    """Persist updated safety limits, budgets, switches, and scoring weights."""
    row = _get_or_create_settings(db, settings)
    for field_name, val in payload.model_dump().items():
        setattr(row, field_name, val)
    db.commit()
    db.refresh(row)
    return payload


@router.get("/usage", response_model=ApiUsageSummaryResponse)
def get_api_usage_summary(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ApiUsageSummaryResponse:
    """Return API request counts and estimated expenditure vs. daily/monthly budgets."""
    sys_row = _get_or_create_settings(db, settings)
    now_utc = datetime.now(UTC)
    day_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    daily_spend = (
        db.scalar(
            select(func.coalesce(func.sum(ApiUsage.estimated_cost_usd), 0.0)).where(
                ApiUsage.created_at >= day_start
            )
        )
        or 0.0
    )
    monthly_spend = (
        db.scalar(
            select(func.coalesce(func.sum(ApiUsage.estimated_cost_usd), 0.0)).where(
                ApiUsage.created_at >= month_start
            )
        )
        or 0.0
    )

    grouped = db.execute(
        select(
            ApiUsage.provider,
            func.coalesce(func.sum(ApiUsage.request_count), 0),
            func.coalesce(func.sum(ApiUsage.estimated_cost_usd), 0.0),
        )
        .where(ApiUsage.created_at >= month_start)
        .group_by(ApiUsage.provider)
    ).all()

    recent = db.scalars(
        select(ApiUsage).order_by(ApiUsage.created_at.desc()).limit(30)
    ).all()

    return ApiUsageSummaryResponse(
        daily_spend_usd=round(float(daily_spend), 4),
        daily_budget_usd=sys_row.daily_api_budget_usd,
        monthly_spend_usd=round(float(monthly_spend), 4),
        monthly_budget_usd=sys_row.monthly_api_budget_usd,
        emergency_cost_stop=sys_row.emergency_cost_stop,
        by_provider=[
            ProviderUsageBreakdown(
                provider=provider,
                requests=int(reqs),
                estimated_cost_usd=round(float(cost), 4),
            )
            for provider, reqs, cost in grouped
        ],
        recent_events=[
            ApiUsageRecordResponse(
                id=ev.id,
                provider=ev.provider,
                operation=ev.operation,
                request_count=ev.request_count,
                estimated_cost_usd=round(ev.estimated_cost_usd, 4),
                created_at=ev.created_at,
            )
            for ev in recent
        ],
    )
