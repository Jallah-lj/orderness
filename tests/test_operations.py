"""Tests for transactional execution, manifests, rollback, and undo."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from orderness.configuration import default_config
from orderness.exceptions import UndoError
from orderness.operations import (
    execute,
    get_transaction,
    latest_undoable,
    list_transactions,
    transactions_dir,
    undo_transaction,
)
from orderness.organizer import MovePlan, build_plan

_permission_unavailable = os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0)


def _snapshot(root: Path) -> dict[str, bytes]:
    """Map of relative path → content for every regular file under *root*."""
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


def _tree(root: Path) -> None:
    (root / "a_first.png").write_bytes(b"first-image-bytes")
    (root / "b_second.png").write_bytes(b"second-image-bytes")
    sub = root / "nested"
    sub.mkdir()
    (sub / "c_doc.pdf").write_bytes(b"pdf-content")


class TestExecute:
    def test_moves_files_and_creates_dirs(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        _tree(root)
        plan = build_plan(root, default_config(), recursive=True)
        manifest = execute(plan)

        assert not (root / "a_first.png").exists()
        assert (root / "Images" / "a_first.png").read_bytes() == b"first-image-bytes"
        assert (root / "Documents" / "c_doc.pdf").read_bytes() == b"pdf-content"
        assert manifest.state == "committed"
        assert all(entry.status == "done" for entry in manifest.entries)
        assert (root / "Images") in manifest.created_dirs

    def test_manifest_written_before_and_after(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        _tree(root)
        plan = build_plan(root, default_config(), recursive=True)
        manifest = execute(plan)

        path = transactions_dir() / f"{manifest.id}.json"
        assert path.is_file()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["state"] == "committed"
        assert len(data["entries"]) == len(plan.actions)
        assert not list(transactions_dir().glob("*.tmp"))

    def test_never_overwrites_existing_file(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "a_first.png").write_bytes(b"fresh-content")
        plan = build_plan(root, default_config(), recursive=True)

        # A file appears at the planned destination between plan and execute.
        (root / "Images").mkdir()
        (root / "Images" / "a_first.png").write_bytes(b"pre-existing")

        manifest = execute(plan)
        assert (root / "Images" / "a_first.png").read_bytes() == b"pre-existing"
        assert (root / "Images" / "a_first (1).png").read_bytes() == b"fresh-content"
        entry = manifest.entries[0]
        assert entry.dest.name == "a_first (1).png"
        assert manifest.state == "committed"

    def test_missing_source_recorded_as_failure(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        _tree(root)
        plan = build_plan(root, default_config(), recursive=True)
        first = sorted(plan.actions, key=lambda a: str(a.src))[0]
        first.src.unlink()

        manifest = execute(plan)
        failed = [e for e in manifest.entries if e.status == "failed"]
        assert len(failed) == 1
        assert "no longer exists" in (failed[0].error or "")
        assert manifest.state == "partial"
        # the other files still moved
        assert (root / "Images" / "b_second.png").exists()

    @pytest.mark.skipif(_permission_unavailable, reason="requires non-root POSIX")
    def test_permission_failure_does_not_abort(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "z_fine.txt").write_bytes(b"ok")
        hold = root / "hold"
        hold.mkdir()
        (hold / "stuck.txt").write_bytes(b"nope")
        # Readable for scanning, but read-only for the rename (move needs
        # write permission on the source directory).
        hold.chmod(0o555)
        try:
            plan = build_plan(root, default_config(), recursive=True)
            manifest = execute(plan)
        finally:
            hold.chmod(0o700)

        assert manifest.state == "partial"
        assert (root / "Documents" / "z_fine.txt").exists()
        statuses = {entry.src.name: entry.status for entry in manifest.entries}
        assert statuses["stuck.txt"] == "failed"
        assert (hold / "stuck.txt").exists()  # never removed on failure

    def test_rollback_on_unexpected_error(
        self, tmp_path: Path, fp_home: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = tmp_path.resolve()
        _tree(root)
        before = _snapshot(root)
        plan = build_plan(root, default_config(), recursive=True)

        real_move = shutil.move

        def flaky_move(src: object, dst: object, *args: object, **kwargs: object) -> str:
            if "b_second" in str(src):
                raise RuntimeError("simulated crash")
            return str(real_move(str(src), str(dst), *args, **kwargs))

        monkeypatch.setattr("orderness.operations.shutil.move", flaky_move)

        with pytest.raises(RuntimeError, match="simulated crash"):
            execute(plan)

        # everything restored exactly as it was
        assert _snapshot(root) == before
        manifests = list_transactions()
        assert manifests[0].state == "rolled_back"

    def test_zero_action_plan(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        plan = MovePlan(root=root)
        manifest = execute(plan)
        assert manifest.state == "committed"
        assert manifest.entries == []

    def test_progress_callback_called(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        _tree(root)
        plan = build_plan(root, default_config(), recursive=True)
        calls: list[tuple[int, int]] = []
        execute(plan, on_move=lambda done, total: calls.append((done, total)))
        total = len(plan.actions)
        assert calls == [(i, total) for i in range(1, total + 1)]


class TestUndo:
    def test_round_trip_restores_tree(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        _tree(root)
        before = _snapshot(root)

        plan = build_plan(root, default_config(), recursive=True)
        execute(plan)
        assert _snapshot(root) != before  # moved

        manifest = latest_undoable()
        assert manifest is not None
        report = undo_transaction(manifest)

        assert _snapshot(root) == before
        assert report.restored == len(plan.actions)
        assert report.conflicts == 0
        assert not (root / "Images").exists()  # created dirs removed
        assert not (root / "Documents").exists()
        assert manifest.state == "undone"

    def test_undo_never_overwrites_reoccupied_path(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "x.png").write_bytes(b"original")
        plan = build_plan(root, default_config(), recursive=True)
        execute(plan)

        # user re-creates a file at the original path
        (root / "x.png").write_bytes(b"brand-new")

        manifest = latest_undoable()
        assert manifest is not None
        report = undo_transaction(manifest)

        assert report.conflicts == 1
        assert report.restored == 0
        assert (root / "x.png").read_bytes() == b"brand-new"  # untouched
        assert (root / "Images" / "x.png").read_bytes() == b"original"  # left in place

    def test_undo_missing_dest_counted(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "x.png").write_bytes(b"original")
        plan = build_plan(root, default_config(), recursive=True)
        execute(plan)
        (root / "Images" / "x.png").unlink()  # user deleted the moved copy

        manifest = latest_undoable()
        assert manifest is not None
        report = undo_transaction(manifest)
        assert report.missing == 1
        assert report.restored == 0

    def test_undo_twice_refused(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "x.png").write_bytes(b"original")
        execute(build_plan(root, default_config(), recursive=True))

        manifest = latest_undoable()
        assert manifest is not None
        undo_transaction(manifest)
        with pytest.raises(UndoError, match="already undone"):
            undo_transaction(manifest)
        assert latest_undoable() is None

    def test_get_transaction_by_prefix(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "x.png").write_bytes(b"original")
        execute(build_plan(root, default_config(), recursive=True))
        full_id = list_transactions()[0].id

        found = get_transaction(full_id[:8])
        assert found.id == full_id

        with pytest.raises(UndoError, match="not found"):
            get_transaction("no-such-transaction")

    def test_list_transactions_newest_first(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "x.png").write_bytes(b"original")
        execute(build_plan(root, default_config(), recursive=True))
        (root / "y.png").write_bytes(b"another")
        execute(build_plan(root, default_config(), recursive=True))

        manifests = list_transactions()
        assert len(manifests) == 2
        assert manifests[0].id > manifests[1].id  # timestamp ids sort chronologically

    def test_corrupt_manifest_skipped(self, fp_home: Path) -> None:
        transactions_dir().mkdir(parents=True, exist_ok=True)
        (transactions_dir() / "junk.json").write_text("{not json", encoding="utf-8")
        assert list_transactions() == []

    def test_undo_state_guard_rejects_rolled_back(self, tmp_path: Path, fp_home: Path) -> None:
        from orderness.operations import _new_manifest, _save

        root = tmp_path.resolve()
        manifest = _new_manifest(root)
        manifest.state = "rolled_back"
        _save(manifest)
        with pytest.raises(UndoError, match="state"):
            undo_transaction(manifest)
