"""Tests for classification and move-plan building (pure planning)."""

from __future__ import annotations

from pathlib import Path

from orderness.configuration import AppConfig, OrgRule, default_config
from orderness.organizer import Classifier, MovePlan, build_plan


def _config_with_rule(rule: OrgRule) -> AppConfig:
    config = default_config()
    config.rules.append(rule)
    return config


class TestClassifier:
    def test_extensions_map_to_folders(self) -> None:
        classifier = Classifier.from_config(default_config())
        assert classifier.classify(Path("photo.jpg")) == "Images"
        assert classifier.classify(Path("report.pdf")) == "Documents"
        assert classifier.classify(Path("song.mp3")) == "Audio"
        assert classifier.classify(Path("clip.mkv")) == "Video"
        assert classifier.classify(Path("backup.zip")) == "Archives"
        assert classifier.classify(Path("main.py")) == "Code"

    def test_unknown_goes_to_other(self) -> None:
        classifier = Classifier.from_config(default_config())
        assert classifier.classify(Path("LICENSE")) == "Other"
        assert classifier.classify(Path("mystery.qqq")) == "Other"

    def test_rule_beats_extension(self) -> None:
        config = _config_with_rule(OrgRule(match="*.csv", target="Spreadsheets"))
        classifier = Classifier.from_config(config)
        # .csv would otherwise be Documents (or Other — either way not the rule)
        assert classifier.classify(Path("data.csv")) == "Spreadsheets"

    def test_disabled_rule_ignored(self) -> None:
        config = _config_with_rule(OrgRule(match="*.csv", target="Spreadsheets", enabled=False))
        classifier = Classifier.from_config(config)
        assert classifier.classify(Path("data.csv")) != "Spreadsheets"

    def test_rule_priority_highest_wins(self) -> None:
        config = default_config()
        config.rules.append(OrgRule(match="*.bak", target="Low", priority=1))
        config.rules.append(OrgRule(match="*.bak", target="High", priority=50))
        classifier = Classifier.from_config(config)
        assert classifier.classify(Path("x.bak")) == "High"

    def test_rule_matching_is_case_insensitive(self) -> None:
        config = _config_with_rule(OrgRule(match="*.BAK", target="Backups"))
        classifier = Classifier.from_config(config)
        assert classifier.classify(Path("x.bak")) == "Backups"
        assert classifier.classify(Path("X.BAK")) == "Backups"

    def test_category_priority_breaks_extension_ties(self) -> None:
        config = default_config()
        config.categories.append(
            config.categories[0].model_copy(
                update={
                    "name": "Screenshots",
                    "folder": "Screenshots",
                    "extensions": [".png"],
                    "priority": 99,
                }
            )
        )
        classifier = Classifier.from_config(config)
        assert classifier.classify(Path("shot.png")) == "Screenshots"


class TestBuildPlan:
    def test_flattens_nested_files_to_root(self, sample_tree: Path) -> None:
        root = sample_tree.resolve()
        plan = build_plan(root, default_config(), exclude_dirs={"node_modules"}, recursive=True)
        dests = {action.dest for action in plan.actions}
        assert root / "Images" / "a.png" in dests
        assert root / "Documents" / "b.pdf" in dests
        assert root / "Documents" / "c.txt" in dests
        assert root / "Code" / "d.py" in dests

    def test_in_place_files_skipped(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        images = root / "Images"
        images.mkdir()
        (images / "keep.png").write_bytes(b"png")
        (root / "loose.png").write_bytes(b"png")
        plan = build_plan(root, default_config(), recursive=True)
        assert len(plan.actions) == 1
        assert plan.actions[0].src == root / "loose.png"
        assert any("already in Images" in line for line in plan.skipped)

    def test_case_variant_category_folder_treated_as_in_place(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        (root / "images").mkdir()
        (root / "images" / "a.png").write_bytes(b"png")
        plan = build_plan(root, default_config(), recursive=True)
        assert plan.actions == []

    def test_extensionless_goes_to_other(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        (root / "LICENSE").write_bytes(b"text")
        plan = build_plan(root, default_config(), recursive=True)
        assert plan.actions[0].dest == root / "Other" / "LICENSE"

    def test_same_basename_renamed_not_overwritten(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        one = root / "one"
        two = root / "two"
        one.mkdir()
        two.mkdir()
        (one / "note.txt").write_bytes(b"first")
        (two / "note.txt").write_bytes(b"second")
        plan = build_plan(root, default_config(), recursive=True)
        dests = sorted(action.dest.name for action in plan.actions)
        assert dests == ["note (1).txt", "note.txt"]
        renamed = [a for a in plan.actions if a.renamed]
        assert len(renamed) == 1

    def test_existing_dest_on_disk_renamed(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        docs = root / "Documents"
        docs.mkdir()
        (docs / "report.pdf").write_bytes(b"old")
        sub = root / "inbox"
        sub.mkdir()
        (sub / "report.pdf").write_bytes(b"new")
        plan = build_plan(root, default_config(), recursive=True)
        assert len(plan.actions) == 1
        assert plan.actions[0].dest == docs / "report (1).pdf"
        assert plan.actions[0].renamed is True

    def test_multi_suffix_collision(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        arch = root / "Archives"
        arch.mkdir()
        (arch / "data.tar.gz").write_bytes(b"old")
        sub = root / "inbox"
        sub.mkdir()
        (sub / "data.tar.gz").write_bytes(b"new")
        plan = build_plan(root, default_config(), recursive=True)
        assert plan.actions[0].dest.name == "data.tar (1).gz"

    def test_hidden_and_excluded_not_planned(self, sample_tree: Path) -> None:
        root = sample_tree.resolve()
        plan = build_plan(root, default_config(), exclude_dirs={"node_modules"}, recursive=True)
        src_names = {action.src.name for action in plan.actions}
        assert "lib.js" not in src_names
        assert ".hidden-file" not in src_names

    def test_plan_is_deterministic(self, sample_tree: Path) -> None:
        root = sample_tree.resolve()
        first = build_plan(root, default_config(), exclude_dirs={"node_modules"}, recursive=True)
        second = build_plan(root, default_config(), exclude_dirs={"node_modules"}, recursive=True)
        assert first == second

    def test_empty_tree_makes_empty_plan(self, tmp_path: Path) -> None:
        plan = build_plan(tmp_path.resolve(), default_config())
        assert plan.actions == []
        assert plan.skipped == []

    def test_rule_target_folder_used(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        (root / "x.csv").write_bytes(b"1,2,3")
        config = _config_with_rule(OrgRule(match="*.csv", target="Spreadsheets"))
        plan = build_plan(root, config)
        assert plan.actions[0].dest == root / "Spreadsheets" / "x.csv"

    def test_plan_serializes_for_dry_run(self, sample_tree: Path) -> None:
        plan = build_plan(
            sample_tree.resolve(), default_config(), exclude_dirs={"node_modules"}, recursive=True
        )
        data = plan.model_dump(mode="json")
        assert data["root"]
        assert isinstance(data["actions"], list)
        assert all("src" in action and "dest" in action for action in data["actions"])

    def test_move_plan_type_importable(self) -> None:
        # MovePlan is part of the public planning API used by reporting/CLI.
        plan = MovePlan(root=Path("/tmp"))
        assert plan.actions == []
