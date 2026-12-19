"""Tests for the recursive scanner."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from filepilot.exceptions import PathValidationError
from filepilot.scanner import scan

_permission_unavailable = os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0)


class TestBasicScan:
    # Note: the scanner has no built-in exclude policy — callers (the CLI,
    # via configuration) supply `exclude_dirs`. Tests mirror that.
    def test_counts_and_sizes(self, sample_tree: Path) -> None:
        result = scan(sample_tree, exclude_dirs={"node_modules"})
        assert result.file_count == 4
        assert result.total_size == 23
        assert result.errors == []

    def test_by_extension(self, sample_tree: Path) -> None:
        result = scan(sample_tree, exclude_dirs={"node_modules"})
        assert result.by_extension == {".pdf": 1, ".png": 1, ".py": 1, ".txt": 1}

    def test_empty_dirs_detected(self, sample_tree: Path) -> None:
        result = scan(sample_tree)
        assert result.empty_dirs == [sample_tree / "empty"]

    def test_hidden_excluded_by_default(self, sample_tree: Path) -> None:
        result = scan(sample_tree)
        names = {entry.path.name for entry in result.files}
        assert ".hidden-file" not in names

    def test_hidden_included_on_request(self, sample_tree: Path) -> None:
        result = scan(sample_tree, include_hidden=True)
        names = {entry.path.name for entry in result.files}
        assert ".hidden-file" in names

    def test_exclude_dirs_respected(self, sample_tree: Path) -> None:
        result = scan(sample_tree, exclude_dirs={"node_modules"})
        names = {entry.path.name for entry in result.files}
        assert "lib.js" not in names

    def test_exclude_is_case_insensitive(self, sample_tree: Path) -> None:
        result = scan(sample_tree, exclude_dirs={"NODE_MODULES"})
        names = {entry.path.name for entry in result.files}
        assert "lib.js" not in names

    def test_files_sorted_deterministically(self, sample_tree: Path) -> None:
        result = scan(sample_tree)
        paths = [str(entry.path) for entry in result.files]
        assert paths == sorted(paths)

    def test_extension_lowercased(self, tmp_path: Path) -> None:
        (tmp_path / "PHOTO.JPG").write_bytes(b"12")
        result = scan(tmp_path)
        assert result.files[0].extension == ".jpg"


class TestEdgeCases:
    def test_missing_path(self, tmp_path: Path) -> None:
        with pytest.raises(PathValidationError, match="does not exist"):
            scan(tmp_path / "absent")

    def test_file_instead_of_directory(self, tmp_path: Path) -> None:
        target = tmp_path / "f.txt"
        target.write_text("x", encoding="utf-8")
        with pytest.raises(PathValidationError, match="not a directory"):
            scan(target)

    def test_empty_root_not_reported_as_empty_dir(self, tmp_path: Path) -> None:
        result = scan(tmp_path)
        assert result.file_count == 0
        assert result.empty_dirs == []

    def test_zero_byte_files_counted(self, tmp_path: Path) -> None:
        (tmp_path / "empty.txt").write_bytes(b"")
        result = scan(tmp_path)
        assert result.file_count == 1
        assert result.total_size == 0

    @pytest.mark.skipif(_permission_unavailable, reason="requires non-root POSIX")
    def test_permission_error_recorded_not_fatal(self, tmp_path: Path) -> None:
        (tmp_path / "readable.txt").write_bytes(b"ok")
        locked = tmp_path / "locked"
        locked.mkdir()
        (locked / "secret.txt").write_bytes(b"1234")
        locked.chmod(0o000)
        try:
            result = scan(tmp_path)
        finally:
            locked.chmod(0o700)
        assert any("Permission denied" in message for message in result.errors)
        # the rest of the tree was still scanned
        assert result.file_count == 1

    def test_symlink_recorded_but_not_followed(self, tmp_path: Path) -> None:
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "a.txt").write_bytes(b"aa")
        try:
            (tmp_path / "link").symlink_to(sub, target_is_directory=True)
        except OSError:
            pytest.skip("symlinks not permitted on this platform")
        result = scan(tmp_path)
        # link recorded as a file entry, sub walked exactly once
        assert result.file_count == 2
        link_entries = [e for e in result.files if e.path.name == "link"]
        assert len(link_entries) == 1

    def test_broken_symlink_recorded(self, tmp_path: Path) -> None:
        try:
            (tmp_path / "dangling").symlink_to(tmp_path / "does-not-exist")
        except OSError:
            pytest.skip("symlinks not permitted on this platform")
        result = scan(tmp_path)
        assert [e.path.name for e in result.files] == ["dangling"]
        assert result.errors == []


class TestScanResultModel:
    def test_computed_fields_in_dump(self, sample_tree: Path) -> None:
        result = scan(sample_tree, exclude_dirs={"node_modules"})
        data = result.model_dump(mode="json")
        assert data["file_count"] == 4
        assert data["total_size"] == 23
        assert data["by_extension"][".png"] == 1
