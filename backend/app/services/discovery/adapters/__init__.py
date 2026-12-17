"""Job source adapter registry."""

from app.core.config import Settings
from app.services.discovery.adapters.adzuna import AdzunaAdapter
from app.services.discovery.adapters.arbeitnow import ArbeitnowAdapter
from app.services.discovery.adapters.ashby import AshbyAdapter
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.adapters.greenhouse import GreenhouseAdapter
from app.services.discovery.adapters.himalayas import HimalayasAdapter
from app.services.discovery.adapters.jobicy import JobicyAdapter
from app.services.discovery.adapters.jsearch import JSearchAdapter
from app.services.discovery.adapters.lever import LeverAdapter
from app.services.discovery.adapters.mock import MockJobAdapter
from app.services.discovery.adapters.remoteok import RemoteOKAdapter
from app.services.discovery.adapters.remotive import RemotiveAdapter
from app.services.discovery.adapters.serpapi import SerpApiAdapter
from app.services.discovery.adapters.serper import SerperAdapter
from app.services.discovery.adapters.themuse import TheMuseAdapter
from app.services.discovery.dedup import JobSearchQuery


def _split_csv(value: str) -> list[str]:
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def build_all_adapters(
    settings: Settings,
    query: JobSearchQuery | None = None,
) -> list[JobSourceAdapter]:
    """Instantiate all registered adapters using runtime settings and optional query boards."""
    gh_boards = (query.greenhouse_boards if query and query.greenhouse_boards else None) or _split_csv(
        settings.greenhouse_board_tokens
    )
    lever_slugs = (query.lever_companies if query and query.lever_companies else None) or _split_csv(
        settings.lever_company_slugs
    )
    ashby_slugs = _split_csv(settings.ashby_board_slugs)

    return [
        SerperAdapter(api_key=settings.serper_api_key),
        SerpApiAdapter(api_key=settings.serpapi_api_key),
        RemoteOKAdapter(enabled=settings.enable_remoteok_source),
        JobicyAdapter(enabled=settings.enable_jobicy_source),
        HimalayasAdapter(enabled=settings.enable_himalayas_source),
        RemotiveAdapter(enabled=settings.enable_remotive_source),
        ArbeitnowAdapter(enabled=settings.enable_arbeitnow_source),
        TheMuseAdapter(api_key=settings.themuse_api_key, enabled=settings.enable_themuse_source),
        GreenhouseAdapter(board_tokens=gh_boards),
        LeverAdapter(company_slugs=lever_slugs),
        AshbyAdapter(board_slugs=ashby_slugs),
        JSearchAdapter(api_key=settings.jsearch_api_key),
        AdzunaAdapter(
            app_id=settings.adzuna_app_id,
            api_key=settings.adzuna_api_key,
            country=settings.adzuna_country,
        ),
        MockJobAdapter(),
    ]


def get_active_adapters(
    settings: Settings,
    query: JobSearchQuery,
) -> list[JobSourceAdapter]:
    """Return adapters that are configured and enabled for the search query."""
    active: list[JobSourceAdapter] = []
    for adapter in build_all_adapters(settings, query):
        if adapter.source_key == "mock":
            if query.include_mock and adapter.is_configured(settings):
                active.append(adapter)
            continue
        if adapter.is_configured(settings):
            active.append(adapter)
    return active


__all__ = [
    "AdzunaAdapter",
    "ArbeitnowAdapter",
    "AshbyAdapter",
    "GreenhouseAdapter",
    "HimalayasAdapter",
    "JSearchAdapter",
    "JobSourceAdapter",
    "JobicyAdapter",
    "LeverAdapter",
    "MockJobAdapter",
    "RemoteOKAdapter",
    "RemotiveAdapter",
    "SerpApiAdapter",
    "SerperAdapter",
    "TheMuseAdapter",
    "build_all_adapters",
    "get_active_adapters",
]
