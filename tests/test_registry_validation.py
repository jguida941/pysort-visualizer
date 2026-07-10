"""Tests for :func:`app.algos.registry.validate_registry`."""

from __future__ import annotations

import pytest

from app.algos.registry import (
    INFO,
    AlgoInfo,
    load_all_algorithms,
    validate_registry,
)


def test_validate_registry_passes_for_all_algorithms() -> None:
    load_all_algorithms()
    # All 13 bundled algorithms should carry complete, well-formed metadata.
    assert len(INFO) == 13
    validate_registry()  # must not raise


def test_validate_registry_reports_all_problems() -> None:
    load_all_algorithms()
    bad_key = "__bad_test_algo__"
    bad = AlgoInfo(
        name=bad_key,
        stable=True,
        in_place=True,
        comparison=True,
        complexity={"best": "O(n)", "avg": "O(n)"},  # missing 'worst'
        description="   ",  # whitespace-only -> counts as empty
    )
    INFO[bad_key] = bad
    try:
        with pytest.raises(ValueError) as excinfo:
            validate_registry()
        message = str(excinfo.value)
        # Both distinct problems are named -- validation does not stop early.
        assert bad_key in message
        assert "description" in message
        assert "worst" in message
    finally:
        # Clean up so the shared INFO registry is not polluted for other tests.
        INFO.pop(bad_key, None)

    # After cleanup the live registry validates cleanly again.
    validate_registry()
