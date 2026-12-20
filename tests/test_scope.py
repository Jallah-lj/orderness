"""Tests for organize scope, unreadable files, and the default categories."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from orderness.cli import app
from orderness.configuration import AppConfig, default_config
from orderness.duplicates import find_duplicates
from orderness.exceptions import ReadError
from orderness.organizer import Classifier, build_plan
from orderness.utils import file_hash

runner = CliRunner()


@pytest.fixture
def project_tree(tmp_path: Path) -> Path:
    """One loose file next to a project folder that must stay whole."""
    (tmp_path / "photo.png").write_text("png", encoding="utf-8")
    project = tmp_path / "my-app"
    (project / "src").mkdir(parents=True)
    (project / "src" / "main.py").write_text("x", encoding="utf-8")
    (project / "readme.md").write_text("x", encoding="utf-8")
    return tmp_path


class TestOrganizeScope:
    def test_subfolders_are_left_alone_by_default(self, project_tree: Path, fp_home: Path) -> None:
        result = runner.invoke(app, ["organize", str(project_tree), "--yes"])
        assert result.exit_code == 0
        assert "1 subfolder(s) left alone" in result.output
        assert (project_tree / "Images" / "photo.png").exists()
        assert (project_tree / "my-app" / "src" / "main.py").exists()
        assert (project_tree / "my-app" / "readme.md").exists()

    def test_recursive_flattens(self, project_tree: Path, fp_home: Path) -> None:
        result = runner.invoke(app, ["organize", str(project_tree), "-r", "--yes"])
        assert result.exit_code == 0
        assert "left alone" not in result.output
        assert (project_tree / "Code" / "main.py").exists()

    def test_category_folders_are_not_reported(self, tmp_path: Path) -> None:
        for name in ("Images", "other", "node_modules", "trip"):
            (tmp_path / name).mkdir()
        plan = build_plan(tmp_path, default_config(), exclude_dirs={"node_modules"})
        assert [folder.name for folder in plan.untouched_dirs] == ["trip"]


class TestUnreadableDuplicates:
    @pytest.fixture
    def locked(self, dup_tree: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        def fake_hash(path: Path, *, algorithm: str = "sha256") -> str:
            if path.name == "two.txt":
                raise ReadError(f"cannot read {path}: locked")
            return file_hash(path, algorithm=algorithm)

        monkeypatch.setattr("orderness.duplicates.file_hash", fake_hash)
        return dup_tree

    def test_command_skips_and_reports(self, locked: Path) -> None:
        result = runner.invoke(app, ["duplicates", str(locked), "--json"])
        assert result.exit_code == 0
        assert json.loads(result.stdout)[0]["count"] == 2
        assert "Skipped 1 unreadable item(s)" in result.stderr
        table = runner.invoke(app, ["duplicates", str(locked)])
        assert table.exit_code == 0
        assert "Skipped 1 unreadable item(s)" in table.stderr

    def test_library_call_still_raises_without_handler(self, locked: Path) -> None:
        with pytest.raises(ReadError, match="locked"):
            find_duplicates(locked)


class TestDefaultCategories:
    @pytest.mark.parametrize(
        ("name", "folder"),
        [
            ("setup.exe", "Installers"),
            ("ubuntu.iso", "Installers"),
            ("app.MSI", "Installers"),
            ("data.csv", "Documents"),
            ("page.html", "Code"),
            ("data.json", "Code"),
        ],
    )
    def test_common_types(self, name: str, folder: str) -> None:
        assert Classifier.from_config(default_config()).classify(Path(name)) == folder

    def test_no_extension_is_claimed_twice(self) -> None:
        extensions = [ext for c in default_config().categories for ext in c.extensions]
        assert len(extensions) == len(set(extensions))

    def test_example_config_matches_defaults(self) -> None:
        example = Path(__file__).parent.parent / "examples" / "orderness.toml"
        config = AppConfig.model_validate(tomllib.loads(example.read_text(encoding="utf-8")))
        assert config.categories == default_config().categories
