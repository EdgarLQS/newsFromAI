"""Read public sources only. Never accept a personal configuration or export free-form metadata."""

import json
import re
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter
from news_from_ai.acquisition.web_fetcher import WebChangelogSourceAdapter
from news_from_ai.config.loader import load_config
from news_from_ai.features.candidates.privacy import find_candidate_privacy_issues
from news_from_ai.storage.news_store.dedup import normalize_url

BEIJING = timezone(timedelta(hours=8))


def project(item, now, days):
    try:
        url = item.url
        p = urlsplit(url)
        title = " ".join(item.title.split())
        stamp = datetime.fromisoformat(item.published_at)
        if (
            item.error
            or not title
            or len(title) > 500
            or stamp.tzinfo is None
            or not now - timedelta(days=days) <= stamp <= now
            or p.scheme != "https"
            or not p.hostname
            or p.username is not None
            or p.query
            or p.port not in (None, 443)
            or re.search(r'[\s<>\\"]', url)
            or len(url) > 2048
        ):
            return None
        row = dict(
            title=title,
            url=url,
            source=item.source_name,
            source_id=item.source_id,
            published_at=stamp.astimezone(UTC).isoformat(),
        )
        if not find_candidate_privacy_issues(row):
            return row
    except (ValueError, TypeError):
        return None


def main():
    config = load_config("datacollection/config.yaml", merge_local=False)
    limits = {
        s["id"]: s.get("max_age_days", 2) for s in config["acquisition"]["rss"]["feeds"]
    }
    rows = {}
    failed = set()
    for adapter in (RssSourceAdapter(), WebChangelogSourceAdapter()):
        for item in adapter.collect(config, "output/runtime.db"):
            if item.error:
                failed.add(item.source_id)
                continue
            row = project(item, datetime.now(UTC), limits.get(item.source_id, 2))
            if row:
                rows.setdefault(normalize_url(row["url"]), row)
    now = datetime.now(UTC)
    if not rows or len(rows) > 2000:
        sys.exit("Invalid batch size")
    doc = dict(
        version=1,
        date=str(now.astimezone(BEIJING).date()),
        generated_at=now.isoformat(),
        failed_sources=sorted(failed),
        items=list(rows.values()),
    )
    path = Path("public/latest.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    print(f"Public links: {len(rows)}, failed sources: {len(failed)}")


if __name__ == "__main__":
    main()
