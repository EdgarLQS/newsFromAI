from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DatePaths:
    root: Path
    date: str

    @property
    def data_dir(self) -> Path:
        return self.root / "output" / "datacollection" / f"data_{self.date}"

    @property
    def editorial_dir(self) -> Path:
        return self.editorial_root / self.date

    @property
    def editorial_root(self) -> Path:
        return self.root / "output" / "editorial"

    @property
    def raw_json(self) -> Path:
        return self.data_dir / "raw.json"

    @property
    def candidate_json(self) -> Path:
        return self.data_dir / "candidate.json"

    @property
    def runtime_db(self) -> Path:
        return self.root / "dbstore" / "runtime_status.db"

    @property
    def seen_titles_db(self) -> Path:
        return self.root / "dbstore" / "seen_titles.db"

    @property
    def story_clusters_db(self) -> Path:
        return self.root / "dbstore" / "story_clusters.db"

    @property
    def news_store_db(self) -> Path:
        return self.root / "dbstore" / "news_store.db"

    def ensure_data_dir(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

def date_paths(date: str, root: str | Path = ".") -> DatePaths:
    return DatePaths(root=Path(root), date=date)
