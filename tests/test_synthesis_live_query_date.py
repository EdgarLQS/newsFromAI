from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from news_from_ai.serve.api.synthesis import (
    _handle_get_synthesis_live,
    _handle_get_synthesis_version,
)
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    DailyIntegration,
    IntegrationItem,
    NewsItem,
    Source,
    SynthesisRun,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


def _seed_date(repo: SQLiteNewsRepository, date: str, title: str) -> None:
    if repo.get_source("src-query") is None:
        repo.add_source(Source(
            id="src-query",
            name="Query Source",
            type="rss",
            tier="primary",
        ))
    item = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "src-query",
            title,
            date,
            url=f"https://example.com/{date}",
        ),
        source_id="src-query",
        source_name="Query Source",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title=title,
        url=f"https://example.com/{date}",
        summary=f"Summary for {date}",
        published_at=f"{date}T08:00:00Z",
        crawled_at=f"{date}T08:05:00Z",
    ))
    integration = repo.add_or_update_daily_integration(DailyIntegration(
        business_date=date,
        status="open",
        version=1,
    ))
    repo.add_integration_item(IntegrationItem(
        integration_id=integration.id,
        news_item_id=item.id,
        decision="added",
    ))
    repo.add_or_update_synthesis_run(SynthesisRun(
        integration_id=integration.id,
        source_version=integration.version,
        status="ready",
    ))


def test_live_and_version_handlers_honor_date_query(tmp_path: Path) -> None:
    paths = date_paths("2026-07-04", tmp_path)
    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()
    _seed_date(repo, "2026-07-03", "Queried date article")
    _seed_date(repo, "2026-07-04", "Default date article")
    repo.close()

    handler = SimpleNamespace(paths=paths)

    live_status, live_response = _handle_get_synthesis_live(
        handler,
        "/api/synthesis/live?date=2026-07-03",
    )
    version_status, version_response = _handle_get_synthesis_version(
        handler,
        "/api/synthesis/version?date=2026-07-03",
    )

    assert live_status == 200
    assert live_response["business_date"] == "2026-07-03"
    first_item = live_response["topics"][0]["items"][0]
    assert first_item["title"] == "Queried date article"
    assert version_status == 200
    assert version_response["business_date"] == "2026-07-03"
    assert version_response["synthesis_status"] == "ready"
