"""Transactional filesystem execution: moves, manifests, rollback, undo.

This is the only module in FilePilot that mutates the filesystem.

Safety model (write-ahead journal):

1. A manifest listing every planned move is written *before* the first move.
2. Each move is a ``shutil.move`` (metadata-preserving, cross-device safe)
   to a collision-checked destination — nothing is ever overwritten.
   The journal is re-written first whenever reality departs from the plan
   (a folder was created, or a destination had to be renamed).
3. Per-file ``OSError`` failures are recorded and skipped; an *unexpected*
   failure rolls back all completed moves and re-raises.
4. ``undo_transaction`` reverses a transaction (even one cut short by a
   crash or power loss), inferring state
   from the disk so a stale manifest can never cause data loss: a file that
   reoccupied its original path is never overwritten (conflict, left alone).
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from filepilot.configuration import filepilot_home
from filepilot.exceptions import OperationError, UndoError
from filepilot.organizer import MovePlan
from filepilot.utils import path_exists

EntryStatus = Literal["planned", "done", "failed", "undone"]
ManifestState = Literal["in_progress", "committed", "partial", "rolled_back", "undone"]

# "in_progress" on disk means the process died before it could finish.
_UNDOABLE_STATES = frozenset({"committed", "partial", "in_progress"})


class TransactionEntry(BaseModel):
    """One file move inside a transaction."""

    src: Path
    dest: Path
    category: str
    status: EntryStatus = "planned"
    error: str | None = None


class TransactionManifest(BaseModel):
    """The write-ahead journal for one organize run."""

    id: str
    created_at: str
    root: Path
    entries: list[TransactionEntry] = []
    created_dirs: list[Path] = []
    state: ManifestState = "in_progress"


class UndoReport(BaseModel):
    """Outcome of undoing a transaction."""

    transaction_id: str
    restored: int = 0
    conflicts: int = 0
    missing: int = 0
    failed: int = 0
    skipped: int = 0
    dirs_removed: int = 0


def transactions_dir() -> Path:
    """Directory holding transaction manifests."""
    return filepilot_home() / "transactions"


def _manifest_path(txn_id: str) -> Path:
    return transactions_dir() / f"{txn_id}.json"


def _save(manifest: TransactionManifest) -> None:
    """Atomically persist a manifest (write to temp, then replace)."""
    path = _manifest_path(manifest.id)
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        raise OperationError(f"cannot write transaction manifest {path}: {exc}") from exc


def _new_manifest(root: Path) -> TransactionManifest:
    now = datetime.now(UTC)
    txn_id = now.strftime("%Y%m%dT%H%M%S%f")
    return TransactionManifest(id=txn_id, created_at=now.isoformat(), root=root)


def _move_one(entry: TransactionEntry, manifest: TransactionManifest) -> None:
    """Perform a single planned move with fresh collision checks."""
    if not path_exists(entry.src):
        entry.status = "failed"
        entry.error = "source no longer exists"
        return

    dest = entry.dest
    counter = 0
    while path_exists(dest):
        counter += 1
        dest = entry.dest.with_name(f"{entry.dest.stem} ({counter}){entry.dest.suffix}")

    try:
        parent = dest.parent
        changed = dest != entry.dest
        if not parent.exists():
            parent.mkdir(parents=True, exist_ok=True)
            if parent not in manifest.created_dirs:
                manifest.created_dirs.append(parent)
                changed = True
        elif not parent.is_dir():
            raise OSError(f"destination parent is not a directory: {parent}")
        entry.dest = dest
        if changed:
            _save(manifest)  # the journal must know the real destination first
        shutil.move(str(entry.src), str(dest))
    except OSError as exc:
        entry.status = "failed"
        entry.error = str(exc)
        return

    entry.status = "done"


def _rollback(attempted: list[TransactionEntry], manifest: TransactionManifest) -> None:
    """Best-effort restore of already-completed moves (reverse order)."""
    for entry in reversed(attempted):
        if path_exists(entry.dest) and not path_exists(entry.src):
            try:
                shutil.move(str(entry.dest), str(entry.src))
                entry.status = "planned"
                entry.error = None
            except OSError as exc:
                entry.status = "failed"
                entry.error = f"rollback failed: {exc}"
    for directory in reversed(manifest.created_dirs):
        with suppress(OSError):
            directory.rmdir()  # only succeeds when empty


def execute(
    plan: MovePlan,
    *,
    on_move: Callable[[int, int], None] | None = None,
) -> TransactionManifest:
    """Execute a move plan transactionally and return the final manifest.

    Raises:
        OperationError: if the manifest cannot be written (before any move).
        BaseException: unexpected errors trigger a full rollback first.
    """
    manifest = _new_manifest(plan.root)
    manifest.entries = [
        TransactionEntry(src=action.src, dest=action.dest, category=action.category)
        for action in plan.actions
    ]

    transactions_dir().mkdir(parents=True, exist_ok=True)
    _save(manifest)  # write-ahead: journal exists before the first move

    total = len(manifest.entries)
    attempted: list[TransactionEntry] = []
    try:
        for index, entry in enumerate(manifest.entries, start=1):
            # Recorded up front: an interrupt may land between move and status.
            attempted.append(entry)
            _move_one(entry, manifest)
            if entry.status == "failed":
                attempted.pop()
            if on_move is not None:
                on_move(index, total)
    except BaseException:
        _rollback(attempted, manifest)
        manifest.state = "rolled_back"
        with suppress(OperationError):
            _save(manifest)  # never mask the original error
        raise

    manifest.state = (
        "committed" if all(entry.status == "done" for entry in manifest.entries) else "partial"
    )
    _save(manifest)
    return manifest


def list_transactions() -> list[TransactionManifest]:
    """All readable manifests, newest first. Corrupt files are skipped."""
    directory = transactions_dir()
    if not directory.is_dir():
        return []
    manifests: list[TransactionManifest] = []
    for path in directory.glob("*.json"):
        try:
            manifests.append(
                TransactionManifest.model_validate_json(path.read_text(encoding="utf-8"))
            )
        except (OSError, ValidationError, ValueError):
            continue
    manifests.sort(key=lambda manifest: manifest.id, reverse=True)
    return manifests


def latest_undoable() -> TransactionManifest | None:
    """The newest transaction in a state that can be undone, if any."""
    for manifest in list_transactions():
        if manifest.state in _UNDOABLE_STATES:
            return manifest
    return None


def get_transaction(txn_id: str) -> TransactionManifest:
    """Fetch a transaction by exact id or unique id prefix."""
    matches = [
        manifest
        for manifest in list_transactions()
        if manifest.id == txn_id or manifest.id.startswith(txn_id)
    ]
    if not matches:
        raise UndoError(f"transaction not found: {txn_id}")
    if len(matches) > 1:
        raise UndoError(f"ambiguous transaction id: {txn_id}")
    return matches[0]


def undo_transaction(manifest: TransactionManifest) -> UndoReport:
    """Reverse a transaction, never overwriting reoccupied paths.

    Files that could not be restored (conflict or error) keep the transaction
    undoable, so the undo can be repeated once the cause is fixed.
    """
    if manifest.state == "undone":
        raise UndoError(f"transaction {manifest.id} is already undone")
    if manifest.state not in _UNDOABLE_STATES:
        raise UndoError(f"cannot undo transaction {manifest.id} in state {manifest.state!r}")

    report = UndoReport(transaction_id=manifest.id)
    interrupted = manifest.state == "in_progress"

    try:
        for entry in reversed(manifest.entries):
            # After a crash, finished moves may still be journaled as "planned".
            moved = entry.status == "done" or (
                interrupted and entry.status == "planned" and not path_exists(entry.src)
            )
            if not moved:
                report.skipped += 1
            else:
                _undo_one(entry, report)

        for directory in reversed(manifest.created_dirs):
            try:
                directory.rmdir()
            except OSError:
                continue  # non-empty or already gone — leave it alone
            report.dirs_removed += 1

        manifest.state = "partial" if report.conflicts or report.failed else "undone"
    finally:
        _save(manifest)  # keep progress even if the undo itself is interrupted
    return report


def _undo_one(entry: TransactionEntry, report: UndoReport) -> None:
    """Move one file back to where it came from, if that is safe."""
    if not path_exists(entry.dest):
        report.missing += 1
        return
    if path_exists(entry.src):
        # Something reoccupied the original path — never overwrite it.
        entry.status = "done"
        report.conflicts += 1
        return
    try:
        # The emptied source folder may have been deleted since.
        entry.src.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(entry.dest), str(entry.src))
    except OSError as exc:
        entry.status = "done"
        entry.error = f"undo failed: {exc}"
        report.failed += 1
    else:
        entry.status = "undone"
        entry.error = None
        report.restored += 1
