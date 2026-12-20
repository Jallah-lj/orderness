"""Duplicate detection: size prefilter, then SHA-256 only where it matters."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Collection
from pathlib import Path

from pydantic import BaseModel, ConfigDict, computed_field

from orderness.exceptions import ReadError
from orderness.scanner import FileEntry, scan
from orderness.utils import file_hash


class DuplicateGroup(BaseModel):
    """A set of files sharing size and content hash."""

    model_config = ConfigDict(frozen=True)

    hash: str
    size: int
    paths: list[Path]

    @computed_field
    @property
    def count(self) -> int:
        return len(self.paths)

    @computed_field
    @property
    def waste(self) -> int:
        """Bytes reclaimable by keeping exactly one copy."""
        return self.size * (len(self.paths) - 1)


def find_duplicates(
    path: Path,
    *,
    min_size: int = 1,
    exclude_dirs: Collection[str] = (),
    include_hidden: bool = False,
    algorithm: str = "sha256",
    on_progress: Callable[[int, int], None] | None = None,
    on_error: Callable[[str], None] | None = None,
) -> list[DuplicateGroup]:
    """Find groups of byte-identical files under *path*.

    Files smaller than *min_size* bytes are ignored (default 1, which also
    skips zero-byte files). Files are grouped by size first; only files that
    share a size are hashed, so large trees stay fast. Symlinks are ignored:
    they take no space of their own, so they are never reclaimable copies.

    Args:
        on_progress: called after each hash with ``(completed, total)`` where
            *total* is the number of files that will be hashed.
        on_error: called with a message for each file or folder that cannot
            be read; the search then carries on without it.

    Raises:
        PathValidationError: if *path* is invalid.
        ValueError: if *min_size* is negative.
        ReadError: if a candidate file is unreadable and *on_error* is not given.
    """
    if min_size < 0:
        raise ValueError(f"min_size must be >= 0, got {min_size}")

    result = scan(path, exclude_dirs=exclude_dirs, include_hidden=include_hidden)
    if on_error is not None:
        for message in result.errors:
            on_error(message)
    candidates = [
        entry for entry in result.files if not entry.is_symlink and min_size <= entry.size
    ]

    by_size: dict[int, list[FileEntry]] = defaultdict(list)
    for entry in candidates:
        by_size[entry.size].append(entry)

    groups: list[DuplicateGroup] = []
    total_to_hash = sum(len(entries) for entries in by_size.values() if len(entries) > 1)
    completed = 0

    for size in sorted(by_size):
        entries = by_size[size]
        if len(entries) < 2:
            continue
        by_digest: dict[str, list[Path]] = defaultdict(list)
        for entry in entries:
            try:
                digest = file_hash(entry.path, algorithm=algorithm)
            except ReadError as exc:
                if on_error is None:
                    raise
                on_error(str(exc))
            else:
                by_digest[digest].append(entry.path)
            completed += 1
            if on_progress is not None:
                on_progress(completed, total_to_hash)
        for digest, paths in by_digest.items():
            if len(paths) > 1:
                groups.append(DuplicateGroup(hash=digest, size=size, paths=sorted(paths, key=str)))

    groups.sort(key=lambda group: (-group.waste, group.size))
    return groups
