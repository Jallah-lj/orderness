"""Recursive directory scanning — read-only, never mutates the filesystem."""

from __future__ import annotations

import os
import stat as stat_module
from collections import Counter
from collections.abc import Collection
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, computed_field

from orderness.utils import is_hidden, is_link, validate_directory


class FileEntry(BaseModel):
    """Metadata for a single discovered file."""

    model_config = ConfigDict(frozen=True)

    path: Path
    size: int
    mtime: float
    extension: str  # lowercased suffix, "" when the file has none
    is_symlink: bool = False


class ScanResult(BaseModel):
    """Everything a scan discovered about a directory tree."""

    root: Path
    files: list[FileEntry] = Field(default_factory=list)
    empty_dirs: list[Path] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    by_category: dict[str, int] = Field(default_factory=dict)
    # Only filled by non-recursive scans; not part of the JSON report.
    unvisited_dirs: list[Path] = Field(default_factory=list, exclude=True)

    @computed_field
    @property
    def file_count(self) -> int:
        return len(self.files)

    @computed_field
    @property
    def total_size(self) -> int:
        return sum(entry.size for entry in self.files)

    @computed_field
    @property
    def by_extension(self) -> dict[str, int]:
        counter: Counter[str] = Counter(entry.extension or "(none)" for entry in self.files)
        return dict(sorted(counter.items()))


def _entry_from_stat(path: Path, stat: os.stat_result) -> FileEntry:
    return FileEntry(
        path=path,
        size=stat.st_size,
        mtime=stat.st_mtime,
        extension=path.suffix.lower(),
        is_symlink=stat_module.S_ISLNK(stat.st_mode),
    )


def scan(
    path: Path,
    *,
    exclude_dirs: Collection[str] = (),
    include_hidden: bool = False,
    recursive: bool = True,
) -> ScanResult:
    """Scan *path* and return a :class:`ScanResult`.

    With ``recursive=False`` only files directly inside *path* are read;
    its subdirectories are listed in ``unvisited_dirs`` instead.

    * Symlinks are recorded as files but never followed (loop safety).
    * Windows directory junctions are skipped: they lead outside the tree.
    * Hidden entries (leading ``.`` or the Windows hidden attribute) are
      skipped unless *include_hidden*.
    * Directory names in *exclude_dirs* are skipped (case-insensitive).
    * Unreadable entries are recorded in ``errors``; the scan continues.
    * The scan root itself is never reported as an "empty directory".

    Raises:
        PathValidationError: if *path* is missing, not a directory, or a root.
    """
    root = validate_directory(path, label="scan target")
    exclude = {name.casefold() for name in exclude_dirs}
    result = ScanResult(root=root)
    stack: list[Path] = [root]

    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            result.errors.append(f"{current}: {exc}")
            continue

        if not entries:
            if current != root:
                result.empty_dirs.append(current)
            continue

        for entry in entries:
            try:
                if not include_hidden and is_hidden(entry):
                    continue
                if entry.is_symlink():
                    # Record the link itself; never follow it (loop safety).
                    result.files.append(_entry_from_stat(entry, entry.lstat()))
                    continue
                if is_link(entry):
                    continue  # junction: never follow, never move
                if entry.is_dir():
                    if entry.name.casefold() not in exclude:
                        (stack if recursive else result.unvisited_dirs).append(entry)
                    continue
                result.files.append(_entry_from_stat(entry, entry.stat()))
            except OSError as exc:
                result.errors.append(f"{entry}: {exc}")

    result.files.sort(key=lambda entry: str(entry.path))
    result.empty_dirs.sort(key=str)
    return result
