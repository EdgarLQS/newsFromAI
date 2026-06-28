"""Core JSON I/O utilities - re-exports from storage.json_io."""

from __future__ import annotations

from news_from_ai.storage.json_io import read_json, write_json, write_json_atomic

__all__ = ["read_json", "write_json", "write_json_atomic"]
