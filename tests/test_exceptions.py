"""Tests for the exception hierarchy and exit-code contract."""

from __future__ import annotations

from filepilot.exceptions import (
    CollisionError,
    ConfigError,
    FilePilotError,
    OperationError,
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
        assert issubclass(exc_type, FilePilotError)


def test_exit_codes() -> None:
    assert FilePilotError.exit_code == 1
    assert ConfigError.exit_code == 3
    assert PathValidationError.exit_code == 1
    assert OperationError.exit_code == 1


def test_errors_are_catchable_with_context() -> None:
    try:
        raise ConfigError("bad config")
    except FilePilotError as exc:
        assert "bad config" in str(exc)
