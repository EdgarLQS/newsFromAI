"""Read public sources only. Never accept a personal configuration or export free-form metadata."""

import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import feedparser
import requests
from bs4 import BeautifulSoup
from catalog import catalog
from privacy import find_candidate_privacy_issues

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


def download(url):
    for attempt in range(2):
        try:
            with requests.get(
                url, timeout=15, stream=True, headers={"User-Agent": "newsFromAI/1.0"}
            ) as res:
                if not attempt and res.status_code in (502, 503, 504):
                    continue
                res.raise_for_status()
                body = bytearray()
                for block in res.iter_content(65536):
                    body.extend(block)
                    if len(body) > 8000000:
                        raise ValueError("size")
                return bytes(body)
        except (requests.Timeout, requests.ConnectionError):
            if attempt:
                raise
    raise requests.Timeout()


def collect(source):
    try:
        items = list(entries(source, download(source["url"])))
        if not items and source["type"] == "web":
            return None, "页面结构异常"
        rows = []
        now = datetime.now(UTC)
        for title, url, t in items:
            item = SimpleNamespace(
                title=title,
                url=url,
                published_at=t.isoformat(),
                source_id=source["id"],
                source_name=source["name"],
                error=None,
            )
            row = project(item, now, source["max_age_days"])
            if row:
                rows.append(row)
        return rows, "正常" if rows else "无符合条件的记录"
    except requests.HTTPError as e:
        return None, f"HTTP {e.response.status_code}"
    except requests.Timeout:
        return None, "请求超时"
    except requests.RequestException:
        return None, "网络错误"
    except (ValueError, OverflowError, RecursionError, TypeError, UnicodeError) as e:
        return None, "超过 8 MB" if str(e) == "size" else "解析失败"


def report(lines):
    content = "\n".join(lines) + "\n"
    print(content)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(content)


def main(mode="collect"):
    sources = catalog(Path("sources.yaml").read_text())
    if mode == "check":
        report([f"配置通过，共 {len(sources)} 个启用来源。"])
        return
    failed = []
    rows = {}
    lines = ["|来源 ID|通过筛选|结果|", "|---|---:|---|"]
    with ThreadPoolExecutor(6) as pool:
        for s, (result, status) in zip(sources, pool.map(collect, sources)):
            lines.append(f"|{s['id']}|{len(result or [])}|{status}|")
            if result is None:
                failed.append(s["id"])
            for x in result or []:
                rows.setdefault(x["url"].rstrip("/"), x)
    now = datetime.now(UTC)
    report(
        [
            f"## {'试采' if mode == 'preview' else '公开采集'} · 去重后 {len(rows)} 条 · 失败 {len(failed)}/{len(sources)}",
            "",
            *lines,
        ]
    )
    if failed:
        print("::warning::失败来源 " + ", ".join(failed))
    if not 1 <= len(rows) <= 2000:
        sys.exit("有效记录数异常，保留旧快照")
    if mode == "preview":
        return
    doc = dict(
        version=1,
        date=str(now.astimezone(BEIJING).date()),
        generated_at=now.isoformat(),
        failed_sources=sorted(failed),
        items=list(rows.values()),
    )
    path = Path("public/latest.json")
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode", choices=["collect", "check", "preview"], default="collect"
    )
    try:
        main(parser.parse_args().mode)
    except ValueError as error:
        sys.exit(str(error))
