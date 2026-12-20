"""Tests for configuration discovery, validation, merging, and init."""

from __future__ import annotations

from pathlib import Path

import pytest

from orderness.configuration import (
    AppConfig,
    Category,
    config_init,
    default_config,
    default_config_path,
    find_config_file,
    load_config,
    to_toml_data,
)
from orderness.exceptions import ConfigError


class TestDefaults:
    def test_default_config_is_valid(self) -> None:
        config = default_config()
        assert config.general.include_hidden is False
        assert config.general.other_folder == "Other"
        assert len(config.categories) >= 6
        assert config.rules == []

    def test_default_config_is_a_fresh_copy(self) -> None:
        first = default_config()
        first.categories.clear()
        assert default_config().categories  # not shared state


class TestCategoryModel:
    def test_extensions_normalized(self) -> None:
        category = Category(name="Docs", folder="Docs", extensions=[".PDF", "txt", ".pdf"])
        assert category.extensions == [".pdf", ".txt"]

    def test_extension_requires_valid_input(self) -> None:
        with pytest.raises(ValueError, match="at least one extension"):
            Category(name="X", folder="X", extensions=[])

    @pytest.mark.parametrize("bad", ["a/b", "..\\x", "sub/dir", "*", "", "a:b", 'a"b', "a?b"])
    def test_bad_folder_rejected(self, bad: str) -> None:
        with pytest.raises(ValueError):
            Category(name="X", folder=bad, extensions=[".a"])

    def test_priority_bounds(self) -> None:
        with pytest.raises(ValueError):
            Category(name="X", folder="X", extensions=[".a"], priority=-1)


class TestAppConfigModel:
    def test_duplicate_folder_rejected(self) -> None:
        with pytest.raises(ValueError, match="duplicate destination folder"):
            AppConfig(
                categories=[
                    Category(name="A", folder="Same", extensions=[".a"]),
                    Category(name="B", folder="same", extensions=[".b"]),
                ]
            )

    def test_duplicate_category_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="duplicate category name"):
            AppConfig(
                categories=[
                    Category(name="Docs", folder="One", extensions=[".a"]),
                    Category(name="docs", folder="Two", extensions=[".b"]),
                ]
            )

    def test_extra_fields_rejected(self, tmp_path: Path) -> None:
        bad = tmp_path / "extra.toml"
        bad.write_text("[general]\nnot_a_setting = true\n", encoding="utf-8")
        with pytest.raises(ConfigError, match="invalid configuration"):
            load_config(bad)


class TestLoading:
    def test_no_config_file_uses_defaults(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)  # no ./.orderness.toml
        monkeypatch.setenv("ORDERNESS_HOME", str(tmp_path / "home"))
        monkeypatch.delenv("ORDERNESS_CONFIG", raising=False)
        config = load_config()
        assert config == default_config()

    def test_loads_project_config(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("ORDERNESS_CONFIG", raising=False)
        (tmp_path / "home").mkdir()
        monkeypatch.setenv("ORDERNESS_HOME", str(tmp_path / "home"))
        (tmp_path / ".orderness.toml").write_text(
            """
[general]
include_hidden = true

[[categories]]
name = "Logs"
folder = "Logs"
extensions = [".log"]
""",
            encoding="utf-8",
        )
        config = load_config()
        assert config.general.include_hidden is True
        # user categories REPLACE defaults
        assert [c.name for c in config.categories] == ["Logs"]
        # untouched general keys fall back to defaults
        assert config.general.other_folder == "Other"

    def test_invalid_toml_raises_config_error(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.toml"
        bad.write_text("[general\n", encoding="utf-8")
        with pytest.raises(ConfigError, match="invalid TOML"):
            load_config(bad)

    def test_validation_error_raises_config_error(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.toml"
        bad.write_text(
            "[general]\ninclude_hidden = 42\n",
            encoding="utf-8",
        )
        with pytest.raises(ConfigError, match="invalid configuration"):
            load_config(bad)

    def test_unknown_top_level_key_rejected(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.toml"
        bad.write_text("[typo_section]\nx = 1\n", encoding="utf-8")
        with pytest.raises(ConfigError, match="unknown top-level keys"):
            load_config(bad)

    def test_explicit_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ConfigError, match="not found"):
            load_config(tmp_path / "absent.toml")

    def test_env_var_config(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        target = tmp_path / "env.toml"
        target.write_text("[general]\nother_folder = 'Bin'\n", encoding="utf-8")
        monkeypatch.setenv("ORDERNESS_CONFIG", str(target))
        assert load_config().general.other_folder == "Bin"

    def test_rules_replaced_and_validated(self, tmp_path: Path) -> None:
        cfg = tmp_path / "rules.toml"
        cfg.write_text(
            """
[[rules]]
match = "*.tar.gz"
target = "Archives"
priority = 100
""",
            encoding="utf-8",
        )
        config = load_config(cfg)
        assert len(config.rules) == 1
        assert config.rules[0].target == "Archives"


class TestDiscovery:
    def test_precedence_explicit_over_env(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        explicit = tmp_path / "explicit.toml"
        explicit.write_text("", encoding="utf-8")
        env_file = tmp_path / "env.toml"
        env_file.write_text("", encoding="utf-8")
        monkeypatch.setenv("ORDERNESS_CONFIG", str(env_file))
        assert find_config_file(explicit) == explicit

    def test_returns_none_when_nothing_exists(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("ORDERNESS_CONFIG", raising=False)
        monkeypatch.setenv("ORDERNESS_HOME", str(tmp_path / "home"))
        assert find_config_file() is None

    def test_default_path_uses_orderness_home(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ORDERNESS_HOME", str(tmp_path / "fp"))
        assert default_config_path() == tmp_path / "fp" / "config.toml"


class TestInit:
    def test_creates_valid_config(self, tmp_path: Path) -> None:
        target = tmp_path / "sub" / "config.toml"
        written = config_init(target)
        assert written == target
        assert target.is_file()
        assert load_config(target) == default_config()

    def test_refuses_overwrite_without_force(self, tmp_path: Path) -> None:
        target = tmp_path / "config.toml"
        config_init(target)
        with pytest.raises(ConfigError, match="already exists"):
            config_init(target)
        config_init(target, force=True)  # allowed

    def test_round_trip_preserves_data(self, tmp_path: Path) -> None:
        config = default_config()
        data = to_toml_data(config)
        assert data["general"]["other_folder"] == "Other"
        assert isinstance(data["categories"], list)
        target = tmp_path / "c.toml"
        config_init(target)
        assert load_config(target) == config
