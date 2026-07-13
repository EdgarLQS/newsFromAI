from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from news_from_ai.features.candidates.export import CandidateExportResult
from news_from_ai.models.candidate import CandidateFile, CandidateItem
from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import DatePaths

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TemporalPrecision = Literal["date", "datetime"]


@dataclass(frozen=True)
class TemporalFact:
    value: str
    parsed: datetime
    precision: TemporalPrecision


def refine_candidate_temporal_precision(
    paths: DatePaths,
    result: CandidateExportResult,
) -> CandidateExportResult:
    """Restore precise first-seen facts without letting future DB state rewrite history.

    The legacy curation store records ``CandidateItem.first_seen`` at date precision.
    Exact observation, NewsItem observation, creation, and crawl timestamps are preferred
    when they fall on the same date. A date-only fact wins only when it is at least one
    calendar day earlier than every exact fact. The final value is still bounded by the
    historical batch ``generatedAt``.
    """
    raw_candidates = result.payload.get("candidates")
    if not isinstance(raw_candidates, list):
        return result

    try:
        candidate_file = CandidateFile.from_dict(read_json(paths.candidate_json))
    except (OSError, KeyError, TypeError, ValueError):
        return result

    source_candidates = _flatten_candidates(candidate_file)
    if len(source_candidates) != len(raw_candidates):
        return result

    payload = copy.deepcopy(result.payload)
    exported = payload["candidates"]
    generated = _temporal_fact(payload.get("generatedAt"))
    warnings = list(result.warnings)

    repo: SQLiteNewsRepository | None = None
    if paths.news_store_db.is_file():
        repo = SQLiteNewsRepository(paths.news_store_db, read_only=True)
        repo.initialize()

    try:
        for candidate, raw_item in zip(source_candidates, exported, strict=True):
            if not isinstance(raw_item, dict):
                continue
            facts = [_temporal_fact(candidate.first_seen)]
            if repo is not None and raw_item.get("idScope") == "global":
                item_id = str(raw_item.get("id") or "").strip()
                if item_id:
                    news = repo.get_news_item(item_id)
                    if news is not None:
                        facts.extend([
                            _temporal_fact(news.observed_at),
                            _temporal_fact(news.created_at),
                            _temporal_fact(news.crawled_at),
                        ])
                    for row in repo._fetchall(
                        """SELECT observed_at
                           FROM news_observations
                           WHERE news_item_id = ?""",
                        (item_id,),
                    ):
                        facts.append(_temporal_fact(row.get("observed_at")))

            selected = _choose_first_seen([fact for fact in facts if fact is not None])
            if selected is None:
                selected = _temporal_fact(raw_item.get("firstSeenAt"))
            if selected is None:
                continue

            if generated is not None and selected.parsed > generated.parsed:
                selected = TemporalFact(
                    value=generated.value,
                    parsed=generated.parsed,
                    precision="datetime",
                )
                warning = (
                    f"候选 {candidate.id} 的首次发现时间晚于批次生成时间，"
                    "已截断为 generatedAt"
                )
                if warning not in warnings:
                    warnings.append(warning)

            raw_item["firstSeenAt"] = selected.value
            raw_item["firstSeenPrecision"] = selected.precision
    finally:
        if repo is not None:
            repo.close()

    return CandidateExportResult(payload=payload, warnings=tuple(warnings))


def _flatten_candidates(candidate_file: CandidateFile) -> list[CandidateItem]:
    categories = sorted(
        candidate_file.categories.values(),
        key=lambda category: category.order,
    )
    return [item for category in categories for item in category.items]


def _choose_first_seen(facts: list[TemporalFact]) -> TemporalFact | None:
    if not facts:
        return None

    exact = sorted(
        (fact for fact in facts if fact.precision == "datetime"),
        key=lambda fact: fact.parsed,
    )
    date_only = sorted(
        (fact for fact in facts if fact.precision == "date"),
        key=lambda fact: fact.parsed,
    )

    if not exact:
        return date_only[0] if date_only else None
    if not date_only:
        return exact[0]

    earliest_exact = exact[0]
    earliest_date = date_only[0]
    if earliest_date.parsed.date() < earliest_exact.parsed.date():
        return earliest_date
    return earliest_exact


def _temporal_fact(value: Any) -> TemporalFact | None:
    text = str(value or "").strip()
    if not text:
        return None

    precision: TemporalPrecision = "date" if _DATE_RE.fullmatch(text) else "datetime"
    if precision == "date":
        normalized = f"{text}T00:00:00Z"
        parsed = datetime.fromisoformat(f"{text}T00:00:00+00:00")
        return TemporalFact(normalized, parsed, precision)

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    parsed = parsed.astimezone(UTC)
    normalized = parsed.isoformat(timespec="seconds").replace("+00:00", "Z")
    return TemporalFact(normalized, parsed, precision)
