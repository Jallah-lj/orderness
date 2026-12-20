"""Shared helpers: path validation, hashing, and display formatting."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
import tempfile
from pathlib import Path

from orderness.exceptions import PathValidationError, ReadError

_HASH_CHUNK_SIZE = 1024 * 1024  # 1 MiB
_UNITS = ("B", "KiB", "MiB", "GiB", "TiB", "PiB")


def human_size(num_bytes: int) -> str:
    """Format a byte count as a human-readable string (binary units).

    >>> human_size(0)
    '0 B'
    >>> human_size(1536)
    '1.5 KiB'
    """
    if num_bytes < 0:
        raise ValueError(f"num_bytes must be >= 0, got {num_bytes}")
    size = float(num_bytes)
    index = 0
    while size >= 1024 and index < len(_UNITS) - 1:
        size /= 1024
        index += 1
    if index == 0:
        return f"{num_bytes} B"
    return f"{size:.1f} {_UNITS[index]}"


def validate_directory(path: Path, *, label: str = "path") -> Path:
    """Validate and resolve a directory path supplied by the user.

    Raises:
        PathValidationError: if the path does not exist, is not a directory,
            or is a filesystem root (Orderness refuses to operate on roots).
    """
    expanded = path.expanduser()
    if not expanded.exists():
        raise PathValidationError(f"{label} does not exist: {path}")
    resolved = expanded.resolve()
    if not resolved.is_dir():
        raise PathValidationError(f"{label} is not a directory: {path}")
    if resolved == Path(resolved.anchor):
        raise PathValidationError(f"refusing to operate on filesystem root: {resolved}")
    return resolved


def file_hash(
    path: Path,
    *,
    algorithm: str = "sha256",
    chunk_size: int = _HASH_CHUNK_SIZE,
) -> str:
    """Compute the hex digest of a file in streaming fashion.

    Raises:
        ReadError: if the file cannot be read.
    """
    try:
        digest = hashlib.new(algorithm)
        with path.open("rb") as handle:
            while chunk := handle.read(chunk_size):
                digest.update(chunk)
    except OSError as exc:
        raise ReadError(f"cannot read {path}: {exc}") from exc
    return digest.hexdigest()


def path_exists(path: Path) -> bool:
    """Whether anything occupies *path*, including a dangling symlink.

    ``Path.exists`` follows links and reports ``False`` for broken ones, which
    would make an occupied destination look free.
    """
    return os.path.lexists(path)


def is_hidden(path: Path) -> bool:
    """Whether *path* is a dotfile or carries the Windows hidden attribute."""
    if path.name.startswith("."):
        return True
    if sys.platform != "win32":
        return False
    return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)


def is_link(path: Path) -> bool:
    """Whether *path* is a symlink or a Windows directory junction."""
    if path.is_symlink():
        return True
    if sys.platform != "win32":
        return False
    return path.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT


def is_case_insensitive_fs(path: Path) -> bool:
    """Best-effort check whether the filesystem at *path* folds case.

    Windows and macOS volumes are treated as case-insensitive by default.
    Elsewhere a short-lived probe file inside *path* settles it: if the
    differently-cased name resolves, the filesystem folds case. A false
    positive only makes collision handling slightly more cautious; a false
    negative cannot occur on the probed directory itself.
    """
    if sys.platform in {"win32", "darwin"}:
        return True
    try:
        with tempfile.TemporaryDirectory(dir=path, prefix=".orderness-probe-") as tmp:
            base = Path(tmp)
            (base / "orderness-probe").touch()
            return (base / "ORDERNESS-PROBE").exists()
    except OSError:
        return False


def relative_display(path: Path, root: Path) -> str:
    """Render *path* relative to *root* when possible, else absolute."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)
