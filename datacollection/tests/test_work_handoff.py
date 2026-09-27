from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "export_work_handoff.py"
SPEC = importlib.util.spec_from_file_location("export_work_handoff", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def _source(root: Path, now: datetime, *, date: str | None = None) -> tuple[Path, str]:
    business_date = date or now.astimezone(MODULE.SHANGHAI).date().isoformat()
    source = root / "output" / "editorial" / business_date / "candidates.json"
    source.parent.mkdir(parents=True)
    source.write_text(
        json.dumps(
            {
                "schemaVersion": "1.0",
                "date": business_date,
                "generatedAt": now.isoformat(),
                "stats": {"candidateCount": 1},
                "candidates": [
                    {"title": "Original title", "url": "https://example.com/news"}
                ],
            }
        ),
        encoding="utf-8",
    )
    return source, business_date


def test_export_writes_consistent_pair(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    source, business_date = _source(tmp_path, now)
    pointer = MODULE.export(tmp_path, business_date, now=now)
    target = tmp_path / "handoff" / "work"
    batch = (target / "candidates.json").read_bytes()
    assert json.loads(batch) == json.loads(source.read_text())
    assert pointer == json.loads((target / "latest.json").read_text())
    assert pointer["candidatesSha256"] == hashlib.sha256(batch).hexdigest()


def test_stale_batch_does_not_replace_existing_handoff(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    source, business_date = _source(tmp_path, now)
    MODULE.export(tmp_path, business_date, now=now)
    target = tmp_path / "handoff" / "work" / "latest.json"
    before = target.read_bytes()
    batch = json.loads(source.read_text())
    batch["generatedAt"] = (now - timedelta(hours=7)).isoformat()
    source.write_text(json.dumps(batch))
    with pytest.raises(ValueError, match="stale"):
        MODULE.export(tmp_path, business_date, now=now)
    assert target.read_bytes() == before


def test_wrong_date_and_bad_count_are_rejected(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    source, business_date = _source(tmp_path, now)
    with pytest.raises(ValueError, match="business date"):
        MODULE.export(tmp_path, "2000-01-01", now=now)
    batch = json.loads(source.read_text())
    batch["stats"]["candidateCount"] = 2
    source.write_text(json.dumps(batch))
    with pytest.raises(ValueError, match="count"):
        MODULE.export(tmp_path, business_date, now=now)
