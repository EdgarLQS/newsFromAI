from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from news_from_ai.config.defaults import VALID_SOURCE_ROLES

# -- Validation helpers -------------------------------------------------------


def _expect_str(value: Any, field: str) -> str:
    """Ensure value is a str (permissive: accept None as empty string)."""
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    raise TypeError(f"{field}: expected str, got {type(value).__name__}")


def _expect_strict_str(value: Any, field: str) -> str:
    """Ensure value is a non-empty str. Rejects None, empty string, and non-str types.

    Use this for required fields where empty or missing values would
    cause data corruption downstream (IDs, URLs, titles).
    """
    if isinstance(value, str) and value.strip():
        return value.strip()
    if value is None:
        raise TypeError(f"{field}: expected non-empty str, got None")
    if isinstance(value, str) and not value.strip():
        raise TypeError(f"{field}: expected non-empty str, got empty string")
    raise TypeError(f"{field}: expected non-empty str, got {type(value).__name__}")


def _expect_str_or_none(value: Any, field: str) -> str | None:
    """Ensure value is str or None."""
    if value is None or isinstance(value, str):
        return value
    raise TypeError(f"{field}: expected str or None, got {type(value).__name__}")


def _expect_list_of_str(value: Any, field: str) -> list[str]:
    """Ensure value is a list of strings."""
    if isinstance(value, list):
        for i, v in enumerate(value):
            if not isinstance(v, str):
                raise TypeError(f"{field}[{i}]: expected str, got {type(v).__name__}")
        return value
    raise TypeError(f"{field}: expected list, got {type(value).__name__}")


def _expect_list_of_dict(value: Any, field: str) -> list[dict[str, str]]:
    """Ensure value is a list of dicts with str keys/values."""
    if isinstance(value, list):
        for i, v in enumerate(value):
            if not isinstance(v, dict):
                raise TypeError(f"{field}[{i}]: expected dict, got {type(v).__name__}")
            for k, kv in v.items():
                if not isinstance(k, str):
                    raise TypeError(
                        f"{field}[{i}].key: expected str, got {type(k).__name__}"
                    )
                if not isinstance(kv, str):
                    raise TypeError(
                        f"{field}[{i}][{k}]: expected str, got {type(kv).__name__}"
                    )
        return value
    raise TypeError(f"{field}: expected list, got {type(value).__name__}")


# -- RawItem -------------------------------------------------------------------


@dataclass
class RawItem:
    source_id: str
    source_name: str
    source_type: str
    source_tier: str
    lang: str
    title: str
    url: str
    summary: str
    published_at: str | None
    crawled_at: str
    error: str | None = None
    # v0.10 material enhancement fields (optional, backward-compatible)
    authors: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    content_text: str | None = None
    external_links: list[str] = field(default_factory=list)
    image_candidates: list[dict[str, str]] = field(default_factory=list)
    external_id: str | None = None
    # v0.25 multi-source enhancement fields (optional, backward-compatible)
    source_rank: int | None = None
    source_heat: float | None = None
    observed_at: str | None = None
    # v0.31 enrichment fields (optional, backward-compatible)
    meta_description: str | None = None
    # v0.32 source provenance role (optional, backward-compatible)
    source_role: str = "primary"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RawItem:
        # Defensive copy to avoid mutating the caller's dict
        data = dict(data)
        # v0.10 backward compatibility: missing material fields get defaults
        defaults: dict[str, Any] = {
            "authors": [],
            "tags": [],
            "content_text": None,
            "external_links": [],
            "image_candidates": [],
            "external_id": None,
            "source_role": "primary",
        }
        for key, default_value in defaults.items():
            if key not in data:
                data[key] = default_value
        # v0.25 backward compatibility: missing multi-source fields get None
        v025_defaults: dict[str, Any] = {
            "source_rank": None,
            "source_heat": None,
            "observed_at": None,
        }
        for key, default_value in v025_defaults.items():
            if key not in data:
                data[key] = default_value
        # v0.31 backward compatibility: unknown enrichment fields are silently ignored
        expected = set(cls.__annotations__)
        for key in list(data):
            if key not in expected:
                del data[key]
        return cls(**data)

    @classmethod
    def validate(cls, data: dict[str, Any]) -> dict[str, Any]:
        """Validate raw item data at acquisition entry point.

        Checks field existence, non-None values, and basic types.
        Returns the validated dict (with defaults applied for missing
        optional fields) on success, or raises TypeError/ValueError
        with a clear message on failure.

        Note: required string fields (source_id, source_name, etc.)
        reject None — null in JSON is NOT silently converted to "".
        This ensures structurally incomplete raw data is caught before
        entering raw.json.

        This is intended to be called before writing raw items to disk,
        not as a replacement for from_dict().
        """
        # Defensive copy
        data = dict(data)

        # Required string fields — reject None, not just missing
        required_str = [
            "source_id", "source_name", "source_type", "source_tier",
            "lang", "title", "url", "summary", "crawled_at",
        ]
        for fname in required_str:
            if fname not in data:
                raise ValueError(f"RawItem.validate: missing required field '{fname}'")
            val = data[fname]
            if val is None:
                raise TypeError(
                    f"RawItem.validate: required field '{fname}' is None"
                )
            data[fname] = _expect_str(val, fname)

        # Parsed time fields
        data["published_at"] = _expect_str_or_none(data.get("published_at"), "published_at")

        data["source_role"] = _expect_str(data.get("source_role", "primary"), "source_role")
        if data["source_role"] not in VALID_SOURCE_ROLES:
            raise ValueError(f"source_role: invalid value {data['source_role']!r}")

        # Optional fields
        data["error"] = _expect_str_or_none(data.get("error"), "error")
        data["content_text"] = _expect_str_or_none(data.get("content_text"), "content_text")
        data["external_id"] = _expect_str_or_none(data.get("external_id"), "external_id")

        # v0.25 optional multi-source fields — accept int/float/None
        data.setdefault("source_rank", None)
        sr = data["source_rank"]
        if sr is not None and not isinstance(sr, int):
            try:
                data["source_rank"] = int(sr)
            except (ValueError, TypeError):
                raise TypeError(
                    f"source_rank: expected int or None, got {type(sr).__name__}"
                ) from None
        data.setdefault("source_heat", None)
        sh = data["source_heat"]
        if sh is not None and not isinstance(sh, (int, float)):
            try:
                data["source_heat"] = float(sh)
            except (ValueError, TypeError):
                raise TypeError(
                    f"source_heat: expected float or None, got {type(sh).__name__}"
                ) from None
        data.setdefault("observed_at", None)
        data["observed_at"] = _expect_str_or_none(data.get("observed_at"), "observed_at")

        # List fields — guard against None values from JSON null
        data["authors"] = _expect_list_of_str(
            data.get("authors") if data.get("authors") is not None else [],
            "authors",
        )
        data["tags"] = _expect_list_of_str(
            data.get("tags") if data.get("tags") is not None else [], "tags"
        )
        data["external_links"] = _expect_list_of_str(
            data.get("external_links") if data.get("external_links") is not None else [],
            "external_links",
        )
        data["image_candidates"] = _expect_list_of_dict(
            data.get("image_candidates") if data.get("image_candidates") is not None else [],
            "image_candidates",
        )

        return data
