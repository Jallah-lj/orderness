"""Tests for the exception hierarchy and exit-code contract."""

from __future__ import annotations

from orderness.exceptions import (
    CollisionError,
    ConfigError,
    OperationError,
    OrdernessError,
    PathValidationError,
    PlanError,
    ReadError,
    UndoError,
)


def test_all_errors_derive_from_base() -> None:
    for exc_type in (
        ConfigError,
        PathValidationError,
        ReadError,
        CollisionError,
        PlanError,
        OperationError,
        UndoError,
    ):
        assert issubclass(exc_type, OrdernessError)


def test_exit_codes() -> None:
    assert OrdernessError.exit_code == 1
    assert ConfigError.exit_code == 3
    assert PathValidationError.exit_code == 1
    assert OperationError.exit_code == 1


def test_errors_are_catchable_with_context() -> None:
    try:
        raise ConfigError("bad config")
    except OrdernessError as exc:
        assert "bad config" in str(exc)
