"""Organization planning: classification and move plans (pure — no side effects).

This module never touches the filesystem beyond reading directories via the
scanner. All mutation happens in :mod:`filepilot.operations`.
"""

from __future__ import annotations

import fnmatch
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from filepilot.configuration import AppConfig, OrgRule
from filepilot.scanner import scan
from filepilot.utils import validate_directory


class MoveAction(BaseModel):
    """A single planned move."""

    src: Path
    dest: Path
    category: str
    renamed: bool = False


class MovePlan(BaseModel):
    """The complete set of moves FilePilot intends to perform."""

    root: Path
    actions: list[MoveAction] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)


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

    def classify(self, path: Path) -> str:
        """Return the destination folder name for *path* (never ``None``)."""
        name = path.name.casefold()
        for rule in self.rules:
            if fnmatch.fnmatchcase(name, rule.match.casefold()):
                return rule.target
        return self.ext_map.get(path.suffix.lower(), self.other_folder)


def _claim_dest(dest: Path, claimed: set[str]) -> tuple[Path, bool]:
    """Pick a free destination, renaming with `` (n)`` on collision.

    Never returns a path that exists on disk or was already claimed by an
    earlier action (case-insensitively).
    """
    candidate = dest
    counter = 0
    while str(candidate).casefold() in claimed or candidate.exists():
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
) -> MovePlan:
    """Build the complete move plan for organizing *path* (flatten to root).

    Semantics:

    * Files land in ``root/<Category>/<original name>`` (flatten mode).
    * Files already in their category folder directly under the root are
      skipped as "already in place".
    * Collisions (same target name, or target exists on disk) are renamed
      with `` (n)`` — never overwritten.
    * Hidden files and excluded directories follow the scanner's rules.

    Raises:
        PathValidationError: if *path* is not a valid directory.
    """
    root = validate_directory(path, label="organize target")
    scan_result = scan(root, exclude_dirs=exclude_dirs, include_hidden=include_hidden)
    classifier = Classifier.from_config(config)
    plan = MovePlan(root=root)
    claimed: set[str] = set()

    for entry in sorted(scan_result.files, key=lambda item: str(item.path)):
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
