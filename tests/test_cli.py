"""Tests for the console entry point and CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from orderness import __version__
from orderness.cli import app

runner = CliRunner()


class TestVersion:
    def test_version_prints_version(self) -> None:
        result = runner.invoke(app, ["version"])
        assert result.exit_code == 0
        assert __version__ in result.output

    def test_no_args_shows_help(self) -> None:
        # Click/Typer groups exit with code 2 when invoked with no arguments
        # and `no_args_is_help=True`.
        result = runner.invoke(app, [])
        assert result.exit_code == 2
        assert "orderness" in result.output.lower()


class TestScanCommand:
    def test_scan_table_output(self, sample_tree: Path) -> None:
        result = runner.invoke(app, ["scan", str(sample_tree)])
        assert result.exit_code == 0
        assert "Files" in result.output
        assert "23 B" in result.output
        assert ".png" in result.output

    def test_scan_json_output(self, sample_tree: Path) -> None:
        result = runner.invoke(app, ["scan", str(sample_tree), "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["file_count"] == 4
        assert data["total_size"] == 23

    def test_scan_missing_path_exits_1(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["scan", str(tmp_path / "absent")])
        assert result.exit_code == 1
        assert "error" in result.output.lower()
        assert "does not exist" in result.output

    def test_scan_exclude_option(self, sample_tree: Path) -> None:
        result = runner.invoke(app, ["scan", str(sample_tree), "--exclude", "deep", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        names = [Path(entry["path"]).name for entry in data["files"]]
        assert "d.py" not in names

    def test_scan_bad_config_exits_3(
        self, sample_tree: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ORDERNESS_CONFIG", str(sample_tree / "no-such-config.toml"))
        result = runner.invoke(app, ["scan", str(sample_tree)])
        assert result.exit_code == 3
        assert "config" in result.output.lower()


class TestReportCommand:
    def test_report_markdown(self, sample_tree: Path) -> None:
        result = runner.invoke(app, ["report", str(sample_tree), "--format", "markdown"])
        assert result.exit_code == 0
        assert "# Orderness scan report" in result.output

    def test_report_json(self, sample_tree: Path) -> None:
        result = runner.invoke(app, ["report", str(sample_tree), "--format", "json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["file_count"] == 4

    def test_report_table_default(self, sample_tree: Path) -> None:
        result = runner.invoke(app, ["report", str(sample_tree)])
        assert result.exit_code == 0
        assert "Files" in result.output

    def test_report_bad_format_exits_2(self, sample_tree: Path) -> None:
        result = runner.invoke(app, ["report", str(sample_tree), "--format", "xml"])
        assert result.exit_code == 2
        assert "unsupported format" in result.output

    def test_report_output_file(self, sample_tree: Path, tmp_path: Path) -> None:
        target = tmp_path / "out" / "report.json"
        result = runner.invoke(
            app, ["report", str(sample_tree), "--format", "json", "-o", str(target)]
        )
        assert result.exit_code == 0
        assert target.is_file()
        data = json.loads(target.read_text(encoding="utf-8"))
        assert data["file_count"] == 4


class TestDuplicatesCommand:
    def test_duplicates_table_output(self, dup_tree: Path) -> None:
        result = runner.invoke(app, ["duplicates", str(dup_tree)])
        assert result.exit_code == 0
        assert "duplicate" in result.output.lower()

    def test_duplicates_json_output(self, dup_tree: Path) -> None:
        result = runner.invoke(app, ["duplicates", str(dup_tree), "--json"])
        assert result.exit_code == 0
        groups = json.loads(result.output)
        assert len(groups) == 1
        assert groups[0]["count"] == 3
        assert groups[0]["waste"] == len(b"same-content-here") * 2

    def test_duplicates_none_found(self, tmp_path: Path) -> None:
        (tmp_path / "only.txt").write_bytes(b"unique-content")
        result = runner.invoke(app, ["duplicates", str(tmp_path)])
        assert result.exit_code == 0
        assert "No duplicate files found" in result.output

    def test_duplicates_missing_path(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["duplicates", str(tmp_path / "absent")])
        assert result.exit_code == 1
        assert "does not exist" in result.output


class TestOrganizeCommand:
    def test_dry_run_moves_nothing(self, sample_tree: Path, fp_home: Path) -> None:
        result = runner.invoke(app, ["organize", str(sample_tree), "--dry-run"])
        assert result.exit_code == 0
        assert "Dry run" in result.output
        assert (sample_tree / "a.png").exists()
        assert not (sample_tree / "Images").exists()

    def test_organize_with_yes(self, sample_tree: Path, fp_home: Path) -> None:
        result = runner.invoke(app, ["organize", str(sample_tree), "--recursive", "--yes"])
        assert result.exit_code == 0
        assert (sample_tree / "Images" / "a.png").read_bytes() == b"12345"
        assert (sample_tree / "Documents" / "b.pdf").exists()
        assert (sample_tree / "Documents" / "c.txt").exists()
        assert (sample_tree / "Code" / "d.py").exists()
        assert not (sample_tree / "a.png").exists()
        # default exclusions and hidden-file policy respected
        assert (sample_tree / "node_modules" / "lib.js").exists()
        assert (sample_tree / ".hidden-file").exists()
        assert "undo" in result.output.lower()

    def test_organize_decline_prompt(self, sample_tree: Path, fp_home: Path) -> None:
        result = runner.invoke(app, ["organize", str(sample_tree)], input="n\n")
        assert result.exit_code == 1
        assert (sample_tree / "a.png").exists()
        assert not (sample_tree / "Images").exists()

    def test_organize_confirm_prompt(self, sample_tree: Path, fp_home: Path) -> None:
        result = runner.invoke(app, ["organize", str(sample_tree)], input="y\n")
        assert result.exit_code == 0
        assert (sample_tree / "Images" / "a.png").exists()

    def test_organize_is_idempotent(self, sample_tree: Path, fp_home: Path) -> None:
        runner.invoke(app, ["organize", str(sample_tree), "--recursive", "--yes"])
        result = runner.invoke(app, ["organize", str(sample_tree), "--recursive", "--yes"])
        assert result.exit_code == 0
        assert "Nothing to organize" in result.output

    def test_organize_missing_path(self, tmp_path: Path, fp_home: Path) -> None:
        result = runner.invoke(app, ["organize", str(tmp_path / "absent"), "--yes"])
        assert result.exit_code == 1
        assert "does not exist" in result.output


class TestUndoCommand:
    def test_undo_restores_tree(self, sample_tree: Path, fp_home: Path) -> None:
        runner.invoke(app, ["organize", str(sample_tree), "--recursive", "--yes"])
        assert (sample_tree / "Images" / "a.png").exists()

        result = runner.invoke(app, ["undo", "--yes"])
        assert result.exit_code == 0
        assert "Restored" in result.output
        assert (sample_tree / "a.png").read_bytes() == b"12345"
        assert (sample_tree / "sub" / "c.txt").exists()
        assert not (sample_tree / "Images").exists()

    def test_undo_list(self, sample_tree: Path, fp_home: Path) -> None:
        runner.invoke(app, ["organize", str(sample_tree), "--recursive", "--yes"])
        result = runner.invoke(app, ["undo", "--list"])
        assert result.exit_code == 0
        assert "committed" in result.output

    def test_undo_list_empty(self, fp_home: Path) -> None:
        result = runner.invoke(app, ["undo", "--list"])
        assert result.exit_code == 0
        assert "No transactions" in result.output

    def test_undo_without_transaction(self, fp_home: Path) -> None:
        result = runner.invoke(app, ["undo", "--yes"])
        assert result.exit_code == 1
        assert "no transaction to undo" in result.output

    def test_undo_decline_prompt(self, sample_tree: Path, fp_home: Path) -> None:
        runner.invoke(app, ["organize", str(sample_tree), "--recursive", "--yes"])
        result = runner.invoke(app, ["undo"], input="n\n")
        assert result.exit_code == 1
        assert (sample_tree / "Images" / "a.png").exists()  # still moved


class TestConfigCommand:
    def test_show_defaults(self, fp_home: Path) -> None:
        result = runner.invoke(app, ["config", "show"])
        assert result.exit_code == 0
        assert "built-in defaults" in result.output
        assert "[general]" in result.output
        assert "Images" in result.output

    def test_path_before_init(self, fp_home: Path) -> None:
        result = runner.invoke(app, ["config", "path"])
        assert result.exit_code == 0
        assert result.output.strip() == str(fp_home / "config.toml")

    def test_init_then_validate_then_show(self, fp_home: Path) -> None:
        init = runner.invoke(app, ["config", "init"])
        assert init.exit_code == 0
        assert (fp_home / "config.toml").is_file()

        validate = runner.invoke(app, ["config", "validate"])
        assert validate.exit_code == 0
        assert "valid" in validate.output

        show = runner.invoke(app, ["config", "show"])
        assert show.exit_code == 0
        assert "source:" in show.output
        assert "config.toml" in show.output

    def test_init_refuses_overwrite(self, fp_home: Path) -> None:
        runner.invoke(app, ["config", "init"])
        again = runner.invoke(app, ["config", "init"])
        assert again.exit_code == 3
        assert "already exists" in again.output

        forced = runner.invoke(app, ["config", "init", "--force"])
        assert forced.exit_code == 0

    def test_validate_invalid_config(self, fp_home: Path) -> None:
        (fp_home / "config.toml").write_text("[general]\ninclude_hidden = 42\n", encoding="utf-8")
        result = runner.invoke(app, ["config", "validate"])
        assert result.exit_code == 3
        assert "invalid configuration" in result.output

    def test_unknown_action_exits_2(self, fp_home: Path) -> None:
        result = runner.invoke(app, ["config", "frobnicate"])
        assert result.exit_code == 2
        assert "unknown action" in result.output
