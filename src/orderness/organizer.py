"""Organization planning: classification and move plans (pure — no side effects).

This module never touches the filesystem beyond reading directories via the
scanner. All mutation happens in :mod:`orderness.operations`.
"""

from __future__ import annotations

import fnmatch
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from orderness.configuration import AppConfig, OrgRule, orderness_home
from orderness.exceptions import PathValidationError
from orderness.scanner import ScanResult, scan
from orderness.utils import path_exists, validate_directory


class MoveAction(BaseModel):
    """A single planned move."""

    src: Path
    dest: Path
    category: str
    renamed: bool = False


class MovePlan(BaseModel):
    """The complete set of moves Orderness intends to perform."""

    root: Path
    actions: list[MoveAction] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    untouched_dirs: list[Path] = Field(default_factory=list)


@dataclass(frozen=True)
class Classifier:
    """Rule-then-extension classifier built from a configuration."""

    rules: tuple[OrgRule, ...]
    ext_map: dict[str, str]
    other_folder: str

    @classmethod
    def from_config(cls, config: AppConfig) -> Classifier:
        enabled_rules = sorted(
            (rule for rule in config.rules if rule.enabled),
            key=lambda rule: -rule.priority,
        )
        ext_map: dict[str, str] = {}
        for category in sorted(config.categories, key=lambda item: -item.priority):
            for extension in category.extensions:
                ext_map.setdefault(extension, category.folder)
        return cls(
            rules=tuple(enabled_rules),
            ext_map=ext_map,
            other_folder=config.general.other_folder,
        )

    def folders(self) -> set[str]:
        """Every folder name this classifier can send files to."""
        return {self.other_folder, *self.ext_map.values(), *(rule.target for rule in self.rules)}

    def classify(self, path: Path) -> str:
        """Return the destination folder name for *path* (never ``None``)."""
        name = path.name.casefold()
        for rule in self.rules:
            if fnmatch.fnmatchcase(name, rule.match.casefold()):
                return rule.target
        return self.ext_map.get(path.suffix.lower(), self.other_folder)


def count_categories(result: ScanResult, config: AppConfig) -> dict[str, int]:
    """Count scanned files per destination category, most common first."""
    classifier = Classifier.from_config(config)
    counts = Counter(classifier.classify(entry.path) for entry in result.files)
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _claim_dest(dest: Path, claimed: set[str]) -> tuple[Path, bool]:
    """Pick a free destination, renaming with `` (n)`` on collision.

    Never returns a path that exists on disk or was already claimed by an
    earlier action (case-insensitively).
    """
    candidate = dest
    counter = 0
    while str(candidate).casefold() in claimed or path_exists(candidate):
        counter += 1
        candidate = dest.with_name(f"{dest.stem} ({counter}){dest.suffix}")
    claimed.add(str(candidate).casefold())
    return candidate, counter > 0


def build_plan(
    path: Path,
    config: AppConfig,
    *,
    exclude_dirs: Collection[str] = (),
    include_hidden: bool = False,
    recursive: bool = False,
) -> MovePlan:
    """Build the complete move plan for organizing *path*.

    Semantics:

    * Only files directly inside *path* are moved, so projects and other
      folders stay whole. ``recursive=True`` also flattens every subfolder.
    * Files land in ``root/<Category>/<original name>``.
    * Files already in their category folder directly under the root are
      skipped as "already in place".
    * Collisions (same target name, or target exists on disk) are renamed
      with `` (n)`` — never overwritten.
    * Hidden files and excluded directories follow the scanner's rules.
    * Orderness's own home (config and undo journals) is never organized.

    Raises:
        PathValidationError: if *path* is not a valid directory, or is inside
            Orderness's own home directory.
    """
    root = validate_directory(path, label="organize target")
    home = orderness_home().resolve()
    if root.is_relative_to(home):
        raise PathValidationError(f"refusing to organize Orderness's own data: {root}")
    scan_result = scan(
        root, exclude_dirs=exclude_dirs, include_hidden=include_hidden, recursive=recursive
    )
    classifier = Classifier.from_config(config)
    destinations = {folder.casefold() for folder in classifier.folders()}
    plan = MovePlan(
        root=root,
        untouched_dirs=[
            folder
            for folder in scan_result.unvisited_dirs
            if folder.name.casefold() not in destinations and folder != home
        ],
    )
    claimed: set[str] = set()

    for entry in sorted(scan_result.files, key=lambda item: str(item.path)):
        if entry.path.is_relative_to(home):
            continue
        category = classifier.classify(entry.path)
        parent = entry.path.parent
        # Already organized? Direct child of root inside its category folder.
        if parent.parent == root and parent.name.casefold() == category.casefold():
            plan.skipped.append(f"{entry.path}: already in {category}")
            continue
        dest = root / category / entry.path.name
        final_dest, renamed = _claim_dest(dest, claimed)
        plan.actions.append(
            MoveAction(src=entry.path, dest=final_dest, category=category, renamed=renamed)
        )

    return plan
