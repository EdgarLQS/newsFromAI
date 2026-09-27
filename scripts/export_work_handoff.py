"""Publish a validated, fresh candidate batch at a stable GitHub read path.

The collector's output remains authoritative. This script only copies the
validated batch and writes a small pointer for the Work briefing task.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")


def export(
    root: Path, business_date: str, *, now: datetime | None = None
) -> dict[str, object]:
    current = (now or datetime.now(UTC)).astimezone(UTC)
    if current.astimezone(SHANGHAI).date().isoformat() != business_date:
        raise ValueError("business date is not today in Asia/Shanghai")

    source = root / "output" / "editorial" / business_date / "candidates.json"
    source_bytes = source.read_bytes()
    batch = json.loads(source_bytes)
    if not isinstance(batch, dict) or batch.get("schemaVersion") != "1.0":
        raise ValueError("unsupported candidate schema")
    if batch.get("date") != business_date:
        raise ValueError("candidate date does not match business date")
    candidates = batch.get("candidates")
    stats = batch.get("stats")
    if not isinstance(candidates, list) or not isinstance(stats, dict):
        raise TypeError("candidate payload is incomplete")
    if len(candidates) > 500 or stats.get("candidateCount") != len(candidates):
        raise ValueError("candidate count is inconsistent")
    generated = datetime.fromisoformat(
        str(batch.get("generatedAt", "")).replace("Z", "+00:00")
    )
    if generated.tzinfo is None or not current - timedelta(
        hours=6
    ) <= generated <= current + timedelta(minutes=5):
        raise ValueError("candidate batch is stale or dated in the future")
    if generated.astimezone(SHANGHAI).date().isoformat() != business_date:
        raise ValueError("candidate generation date does not match business date")

    canonical = (
        json.dumps(batch, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    pointer: dict[str, object] = {
        "schemaVersion": 1,
        "businessDate": business_date,
        "generatedAt": batch["generatedAt"],
        "candidateCount": len(candidates),
        "candidatesPath": "handoff/work/candidates.json",
        "candidatesSha256": digest,
    }
    target = root / "handoff" / "work"
    target.mkdir(parents=True, exist_ok=True)
    # The workflow commits both paths together; a failed collection leaves the
    # previous batch in place, which the reader must reject by businessDate.
    (target / "candidates.json").write_bytes(canonical)
    (target / "latest.json").write_text(
        json.dumps(pointer, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return pointer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    pointer = export(args.root, args.date)
    print(
        json.dumps(
            {
                "businessDate": pointer["businessDate"],
                "candidateCount": pointer["candidateCount"],
            }
        )
    )


if __name__ == "__main__":
    main()
