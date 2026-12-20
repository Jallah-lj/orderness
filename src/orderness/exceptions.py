"""Orderness exception hierarchy.

Every error raised on purpose by Orderness derives from :class:`OrdernessError`
so the CLI can map it to a documented exit code:

* ``0`` — success
* ``1`` — runtime error (default for :class:`OrdernessError`)
* ``2`` — usage error (raised by Typer/Click itself)
* ``3`` — configuration error (:class:`ConfigError`)
"""

from __future__ import annotations


class OrdernessError(Exception):
    """Base class for all Orderness errors."""

    exit_code: int = 1


class ConfigError(OrdernessError):
    """Invalid, missing, or unreadable configuration."""

    exit_code: int = 3


class PathValidationError(OrdernessError):
    """A user-supplied path failed validation (missing, wrong type, unsafe)."""


class ReadError(OrdernessError):
    """A file or directory could not be read (permissions, I/O)."""


class CollisionError(OrdernessError):
    """A destination exists and must not be overwritten."""


class PlanError(OrdernessError):
    """A move plan is invalid or cannot be built."""


class OperationError(OrdernessError):
    """A filesystem operation failed while executing a plan."""


class UndoError(OrdernessError):
    """A transaction could not be undone."""
