"""FilePilot exception hierarchy.

Every error raised on purpose by FilePilot derives from :class:`FilePilotError`
so the CLI can map it to a documented exit code:

* ``0`` — success
* ``1`` — runtime error (default for :class:`FilePilotError`)
* ``2`` — usage error (raised by Typer/Click itself)
* ``3`` — configuration error (:class:`ConfigError`)
"""

from __future__ import annotations


class FilePilotError(Exception):
    """Base class for all FilePilot errors."""

    exit_code: int = 1


class ConfigError(FilePilotError):
    """Invalid, missing, or unreadable configuration."""

    exit_code: int = 3


class PathValidationError(FilePilotError):
    """A user-supplied path failed validation (missing, wrong type, unsafe)."""


class ReadError(FilePilotError):
    """A file or directory could not be read (permissions, I/O)."""


class CollisionError(FilePilotError):
    """A destination exists and must not be overwritten."""


class PlanError(FilePilotError):
    """A move plan is invalid or cannot be built."""


class OperationError(FilePilotError):
    """A filesystem operation failed while executing a plan."""


class UndoError(FilePilotError):
    """A transaction could not be undone."""
