"""Tests for Source Adapter interface and registry."""

from __future__ import annotations

from typing import Any

import pytest

from news_from_ai.acquisition.adapter import (
    SourceAdapter,
    get_adapter,
    list_adapters,
    register_adapter,
)


def test_adapter_is_abstract() -> None:
    """SourceAdapter ABC cannot be instantiated directly."""
    with pytest.raises(TypeError):
        SourceAdapter()  # type: ignore[abstract]


def test_adapter_requires_source_type_and_collect() -> None:
    """A concrete adapter must implement source_type and collect."""
    with pytest.raises(TypeError):

        class IncompleteAdapter(SourceAdapter):  # type: ignore[abstract]
            pass

        IncompleteAdapter()


def test_concrete_adapter_works() -> None:
    """A fully implemented adapter can be instantiated and called."""

    class TestAdapter(SourceAdapter):
        source_type = "test"

        def collect(
            self, config: dict[str, Any], runtime_db: str
        ) -> list[Any]:
            return []

    adapter = TestAdapter()
    assert adapter.source_type == "test"
    assert adapter.collect({}, "") == []


def test_missing_source_type_class_var_raises() -> None:
    """Subclass without source_type class variable raises TypeError."""
    with pytest.raises(TypeError, match="must define"):

        class NoType(SourceAdapter):  # type: ignore[type-var]
            source_type = ""

            def collect(self, config: dict[str, Any], runtime_db: str) -> list[Any]:
                return []


def test_register_and_get_adapter() -> None:
    """Adapter registry stores and retrieves adapters by source_type."""

    class TestAdapter(SourceAdapter):
        source_type = "test-registry"

        def collect(
            self, config: dict[str, Any], runtime_db: str
        ) -> list[Any]:
            return []

    register_adapter(TestAdapter)
    try:
        retrieved = get_adapter("test-registry")
        assert retrieved is TestAdapter
    finally:
        from news_from_ai.acquisition.adapter import _adapters

        _adapters.pop("test-registry", None)


def test_register_duplicate_type_raises() -> None:
    """Registering a second adapter with the same source_type raises ValueError."""

    class FirstAdapter(SourceAdapter):
        source_type = "duplicate-test"

        def collect(
            self, config: dict[str, Any], runtime_db: str
        ) -> list[Any]:
            return []

    class SecondAdapter(SourceAdapter):
        source_type = "duplicate-test"

        def collect(
            self, config: dict[str, Any], runtime_db: str
        ) -> list[Any]:
            return []

    register_adapter(FirstAdapter)
    try:
        with pytest.raises(ValueError, match="already registered"):
            register_adapter(SecondAdapter)
    finally:
        from news_from_ai.acquisition.adapter import _adapters

        _adapters.pop("duplicate-test", None)


def test_get_adapter_unknown_type_raises() -> None:
    """Getting an unregistered adapter type raises KeyError."""
    with pytest.raises(KeyError, match="No adapter registered"):
        get_adapter("non-existent-type")


def test_list_adapters() -> None:
    """list_adapters returns all registered adapter type names."""

    class AdapterA(SourceAdapter):
        source_type = "adapter-a"

        def collect(
            self, config: dict[str, Any], runtime_db: str
        ) -> list[Any]:
            return []

    class AdapterB(SourceAdapter):
        source_type = "adapter-b"

        def collect(
            self, config: dict[str, Any], runtime_db: str
        ) -> list[Any]:
            return []

    register_adapter(AdapterA)
    register_adapter(AdapterB)
    try:
        types = list_adapters()
        assert "adapter-a" in types
        assert "adapter-b" in types
    finally:
        from news_from_ai.acquisition.adapter import _adapters

        _adapters.pop("adapter-a", None)
        _adapters.pop("adapter-b", None)


def test_register_same_class_twice_ok() -> None:
    """Re-registering the same adapter class is a no-op (not an error)."""
    from news_from_ai.acquisition.adapter import _adapters

    class SameAdapter(SourceAdapter):
        source_type = "same-test"

        def collect(self, config: dict[str, Any], runtime_db: str) -> list[Any]:
            return []

    try:
        register_adapter(SameAdapter)
        register_adapter(SameAdapter)  # same class again — should not raise
        retrieved = get_adapter("same-test")
        assert retrieved is SameAdapter
    finally:
        _adapters.pop("same-test", None)