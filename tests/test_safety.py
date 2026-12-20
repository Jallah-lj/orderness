"""Regression tests for crash recovery, link handling, and self-protection."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from orderness.cli import app
from orderness.configuration import default_config
from orderness.duplicates import find_duplicates
from orderness.exceptions import PathValidationError
from orderness.operations import (
    TransactionManifest,
    execute,
    latest_undoable,
    list_transactions,
    transactions_dir,
    undo_transaction,
)
from orderness.organizer import MovePlan, build_plan
from orderness.reporting import render_plan, renderable_to_text
from orderness.scanner import scan

runner = CliRunner()


def _symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks are not available here")


def _crash_after_moves(
    plan: MovePlan, monkeypatch: pytest.MonkeyPatch, *, moves: int
) -> TransactionManifest:
    """Run *plan*, then put back the journal exactly as a hard kill would leave it."""
    real_move = shutil.move
    journal: dict[str, str] = {}
    count = 0

    def spy(src: str, dst: str) -> str:
        nonlocal count
        count += 1
        if count > moves:
            raise OSError("process is gone")
        result = str(real_move(src, dst))
        path = next(transactions_dir().glob("*.json"))
        journal["text"] = path.read_text(encoding="utf-8")
        return result

    with monkeypatch.context() as patch:
        patch.setattr("orderness.operations.shutil.move", spy)
        manifest = execute(plan)
    path = transactions_dir() / f"{manifest.id}.json"
    path.write_text(journal["text"], encoding="utf-8")
    recovered = latest_undoable()
    assert recovered is not None
    assert recovered.state == "in_progress"
    return recovered


class TestCrashRecovery:
    def test_undo_after_hard_kill(
        self, tmp_path: Path, fp_home: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = tmp_path.resolve()
        for name in ("a.png", "b.png", "c.png"):
            (root / name).write_text(name, encoding="utf-8")
        manifest = _crash_after_moves(build_plan(root, default_config()), monkeypatch, moves=2)

        report = undo_transaction(manifest)

        assert (report.restored, report.skipped) == (2, 1)
        assert sorted(p.name for p in root.iterdir()) == ["a.png", "b.png", "c.png"]
        assert latest_undoable() is None

    def test_journal_knows_renamed_destination(
        self, tmp_path: Path, fp_home: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = tmp_path.resolve()
        (root / "a.png").write_text("mine", encoding="utf-8")
        plan = build_plan(root, default_config())
        (root / "Images").mkdir()
        (root / "Images" / "a.png").write_text("other", encoding="utf-8")

        undo_transaction(_crash_after_moves(plan, monkeypatch, moves=1))

        assert (root / "a.png").read_text(encoding="utf-8") == "mine"
        assert (root / "Images" / "a.png").read_text(encoding="utf-8") == "other"

    def test_interrupt_right_after_move_is_rolled_back(
        self, tmp_path: Path, fp_home: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = tmp_path.resolve()
        (root / "a.png").write_text("a", encoding="utf-8")
        real_move = shutil.move
        interrupted = False

        def interrupt(src: str, dst: str) -> str:
            nonlocal interrupted
            result = str(real_move(src, dst))
            if not interrupted:
                interrupted = True
                raise KeyboardInterrupt
            return result

        monkeypatch.setattr("orderness.operations.shutil.move", interrupt)
        with pytest.raises(KeyboardInterrupt):
            execute(build_plan(root, default_config()))

        assert (root / "a.png").exists()
        assert list_transactions()[0].state == "rolled_back"


class TestUndoRetry:
    def test_conflict_can_be_retried(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "x.png").write_text("original", encoding="utf-8")
        execute(build_plan(root, default_config()))
        (root / "x.png").write_text("new", encoding="utf-8")

        first = runner.invoke(app, ["undo", "--yes"])
        assert first.exit_code == 1
        assert "conflict" in first.output

        (root / "x.png").unlink()
        second = runner.invoke(app, ["undo", "--yes"])
        assert second.exit_code == 0
        assert (root / "x.png").read_text(encoding="utf-8") == "original"

    def test_recreates_deleted_source_folder(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "trip").mkdir()
        (root / "trip" / "x.png").write_text("x", encoding="utf-8")
        execute(build_plan(root, default_config(), recursive=True))
        (root / "trip").rmdir()

        manifest = latest_undoable()
        assert manifest is not None
        assert undo_transaction(manifest).restored == 1
        assert (root / "trip" / "x.png").exists()


class TestLinks:
    def test_dangling_symlink_is_not_overwritten(self, tmp_path: Path, fp_home: Path) -> None:
        root = tmp_path.resolve()
        (root / "a.png").write_text("a", encoding="utf-8")
        (root / "Images").mkdir()
        link = root / "Images" / "a.png"
        _symlink(link, root / "nowhere.png")

        execute(build_plan(root, default_config()))

        assert link.is_symlink()
        assert (root / "Images" / "a (1).png").read_text(encoding="utf-8") == "a"

    def test_symlinks_are_not_duplicates(self, tmp_path: Path) -> None:
        (tmp_path / "real.txt").write_text("content", encoding="utf-8")
        _symlink(tmp_path / "link1.txt", tmp_path / "real.txt")
        _symlink(tmp_path / "link2.txt", tmp_path / "real.txt")
        _symlink(tmp_path / "gone1.txt", tmp_path / "missing")
        _symlink(tmp_path / "gone2.txt", tmp_path / "missing")
        assert find_duplicates(tmp_path) == []

    @pytest.mark.skipif(sys.platform != "win32", reason="junctions are Windows-only")
    def test_junction_is_not_followed(
        self, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
    ) -> None:
        outside = tmp_path_factory.mktemp("outside")
        (outside / "private.txt").write_text("x", encoding="utf-8")
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(tmp_path / "junction"), str(outside)],
            check=True,
            capture_output=True,
        )
        assert scan(tmp_path).files == []


@pytest.mark.skipif(sys.platform != "win32", reason="hidden attribute is Windows-only")
class TestWindowsHidden:
    def test_hidden_attribute_is_respected(self, tmp_path: Path) -> None:
        (tmp_path / "a.txt").write_text("a", encoding="utf-8")
        (tmp_path / "desktop.ini").write_text("x", encoding="utf-8")
        folder = tmp_path / "secret"
        folder.mkdir()
        (folder / "b.txt").write_text("b", encoding="utf-8")
        for target in (tmp_path / "desktop.ini", folder):
            subprocess.run(["attrib", "+h", str(target)], check=True)

        plan = build_plan(tmp_path, default_config())
        assert [action.src.name for action in plan.actions] == ["a.txt"]
        assert scan(tmp_path, include_hidden=True).file_count == 3


class TestOwnData:
    def test_refuses_to_organize_home(self, fp_home: Path) -> None:
        transactions_dir().mkdir()
        for target in (fp_home, transactions_dir()):
            with pytest.raises(PathValidationError, match="Orderness's own data"):
                build_plan(target, default_config())

    def test_home_inside_target_is_left_alone(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        home = tmp_path / ".orderness"
        home.mkdir()
        (home / "config.toml").write_text("", encoding="utf-8")
        (tmp_path / "a.png").write_text("a", encoding="utf-8")
        monkeypatch.setenv("ORDERNESS_HOME", str(home))
        plan = build_plan(tmp_path, default_config(), include_hidden=True)
        assert [action.src.name for action in plan.actions] == ["a.png"]


class TestOutput:
    def test_category_breakdown(self, sample_tree: Path) -> None:
        expected = {"Documents": 2, "Code": 1, "Images": 1}
        data = runner.invoke(app, ["scan", str(sample_tree), "--json"])
        assert json.loads(data.stdout)["by_category"] == expected
        markdown = runner.invoke(app, ["report", str(sample_tree), "--format", "markdown"])
        assert "| Documents | 2 |" in markdown.stdout
        assert "By category" in runner.invoke(app, ["scan", str(sample_tree)]).stdout

    def test_brackets_in_names_survive(self, tmp_path: Path) -> None:
        (tmp_path / "[draft].txt").write_text("x", encoding="utf-8")
        text = renderable_to_text(render_plan(build_plan(tmp_path, default_config())))
        assert text.count("[draft].txt") == 2

    def test_errors_go_to_stderr(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["scan", str(tmp_path / "absent"), "--json"])
        assert result.stdout == ""
        assert "does not exist" in result.stderr

    def test_unencodable_names_do_not_crash(self, tmp_path: Path) -> None:
        (tmp_path / "snow-\u2603.txt").write_text("x", encoding="utf-8")
        code = "from orderness.cli import main; main()"
        for extra in ([], ["--json"]):
            done = subprocess.run(
                [sys.executable, "-X", "utf8=0", "-c", code, "scan", str(tmp_path), *extra],
                capture_output=True,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            )
            assert done.returncode == 0, done.stderr
