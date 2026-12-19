"""Shared fixtures: sample directory trees for filesystem tests."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def sample_tree(tmp_path: Path) -> Path:
    """A small messy tree: 4 content files, 1 hidden, 1 excluded dir, 1 empty dir.

    Expected default scan: 4 files, 23 bytes total, 1 empty dir.
    """
    (tmp_path / "a.png").write_bytes(b"12345")  # 5
    (tmp_path / "b.pdf").write_bytes(b"1234567890")  # 10
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "c.txt").write_bytes(b"x")  # 1
    deep = sub / "deep"
    deep.mkdir()
    (deep / "d.py").write_bytes(b"print()")  # 7
    (tmp_path / "empty").mkdir()
    (tmp_path / ".hidden-file").write_text("hidden", encoding="utf-8")
    node_modules = tmp_path / "node_modules"
    node_modules.mkdir()
    (node_modules / "lib.js").write_bytes(b"zz")
    return tmp_path


@pytest.fixture
def dup_tree(tmp_path: Path) -> Path:
    """Tree with one duplicate group (3 copies) and one unique file."""
    (tmp_path / "one.txt").write_bytes(b"same-content-here")
    (tmp_path / "two.txt").write_bytes(b"same-content-here")
    (tmp_path / "three.txt").write_bytes(b"same-content-here")
    (tmp_path / "unique.txt").write_bytes(b"totally-different!")
    return tmp_path


@pytest.fixture
def fp_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolated FILEPILOT_HOME (transactions + config) outside the test tree."""
    home = tmp_path_factory.mktemp("filepilot-home")
    monkeypatch.setenv("FILEPILOT_HOME", str(home))
    return home
