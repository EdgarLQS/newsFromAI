"""Source Adapter interface and registry.

Each SourceAdapter subclass represents one source type (e.g. RSS, API, web scrape).
The registry maps source_type -> adapter class for dispatch during collection.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

# -- Registry ------------------------------------------------------------------

_adapters: dict[str, type[SourceAdapter]] = {}


def register_adapter(cls: type[SourceAdapter]) -> None:
    """Register a SourceAdapter subclass by its source_type.

    Raises ValueError if a different adapter is already registered
    for the same source_type.
    """
    stype: str = cls.source_type
    if stype in _adapters and _adapters[stype] is not cls:
        raise ValueError(
            f"Adapter for source_type '{stype}' already registered: "
            f"{_adapters[stype].__name__}"
        )
    _adapters[stype] = cls


def get_adapter(source_type: str) -> type[SourceAdapter]:
    """Look up a registered adapter class by source_type.

    Raises KeyError if no adapter is registered for the given type.
    """
    if source_type not in _adapters:
        raise KeyError(
            f"No adapter registered for source_type '{source_type}'"
        )
    return _adapters[source_type]


def list_adapters() -> list[str]:
    """Return the list of registered adapter source_type strings."""
    return list(_adapters.keys())


# -- Abstract base -------------------------------------------------------------


class SourceAdapter(ABC):
    """Abstract base for a source data collector.

    Each concrete adapter:
    - Declares a unique ``source_type`` class attribute (e.g. ``"rss"``).
    - Implements ``collect(config, runtime_db)`` which returns a list of
      ``RawItem`` instances originating from that type of source.

    Subclasses **must** define ``source_type`` as a class-level string.
    """

    source_type: str = ""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Enforce that every concrete subclass defines ``source_type``."""
        super().__init_subclass__(**kwargs)
        if not isinstance(cls.source_type, str) or not cls.source_type:
            raise TypeError(
                f"{cls.__name__} must define a non-empty class-level "
                f"``source_type`` string"
            )

    @abstractmethod
    def collect(self, config: dict[str, Any], runtime_db: str) -> list[Any]:
        """Collect raw items from all configured sources of this type.

        Args:
            config: The full application config dict.
            runtime_db: Path to the runtime SQLite database for recording
                        source run status.

        Returns:
            List of RawItem instances. On per-source failures, the adapter
            should emit an error RawItem rather than raising.

        Error isolation: a failure in one source must not prevent other
        sources of the same type from being collected.
        """
