"""Read public sources only. Never accept a personal configuration or export free-form metadata."""

import feedparser
import requests
import yaml
from types import SimpleNamespace
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor
from privacy import find_candidate_privacy_issues
import json
import re
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit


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
            or not title.isprintable()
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
    except (ValueError, TypeError, OverflowError):
        return None


def entries(source, body):
    if source["type"] == "web":
        soup = BeautifulSoup(body, "html.parser")
        for tag in soup.find_all(id=re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")):
            btn = tag.find("button")
            title = btn.find_next_sibling("div") if btn else None
            if not title:
                continue
            try:
                stamp = datetime.strptime(tag["id"], "%Y-%m-%d").replace(tzinfo=BEIJING)
            except ValueError:
                continue
            yield (
                title.get_text(" ", strip=True),
                source["url"] + "#" + tag["id"],
                stamp,
            )
    else:
        feed = feedparser.parse(body)
        if not feed.version or (feed.bozo and not feed.entries):
            raise ValueError("invalid feed")
        for row in feed.entries:
            t = row.get("published_parsed") or row.get("updated_parsed")
            if t and row.get("title") and row.get("link"):
                yield row.title, row.link, datetime(*t[:6], tzinfo=UTC)


def collect(source):
    try:
        with requests.get(
            source["url"],
            timeout=18,
            stream=True,
            headers={"User-Agent": "newsFromAI/1.0"},
        ) as res:
            res.raise_for_status()
            body = bytearray()
            for block in res.iter_content(65536):
                body.extend(block)
                if len(body) > 8000000:
                    raise ValueError("size")
        items = list(entries(source, bytes(body)))
        if not items and source["type"] == "web":
            return None
        rows = []
        for title, url, t in items:
            item = SimpleNamespace(
                title=title,
                url=url,
                published_at=t.isoformat(),
                source_id=source["id"],
                source_name=source["name"],
                error=None,
            )
            row = project(item, datetime.now(UTC), source["max_age_days"])
            if row:
                rows.append(row)
        return rows
    except (
        requests.RequestException,
        ValueError,
        OverflowError,
        RecursionError,
        TypeError,
    ):
        return None


def main():
    sources = yaml.safe_load(Path("sources.yaml").read_text())
    failed = set()
    rows = {}
    with ThreadPoolExecutor(6) as pool:
        for s, result in zip(sources, pool.map(collect, sources)):
            if result is None:
                failed.add(s["id"])
            else:
                for x in result:
                    rows.setdefault(x["url"].rstrip("/"), x)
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
