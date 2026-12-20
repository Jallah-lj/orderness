"""Tests for duplicate detection."""

from __future__ import annotations

from pathlib import Path

import pytest

from orderness.duplicates import DuplicateGroup, find_duplicates


class TestFindDuplicates:
    def test_identical_files_grouped(self, dup_tree: Path) -> None:
        groups = find_duplicates(dup_tree)
        assert len(groups) == 1
        group = groups[0]
        assert group.count == 3
        assert group.size == len(b"same-content-here")
        assert {p.name for p in group.paths} == {"one.txt", "two.txt", "three.txt"}

    def test_waste_is_size_times_copies_minus_one(self, dup_tree: Path) -> None:
        group = find_duplicates(dup_tree)[0]
        assert group.waste == group.size * 2

    def test_same_size_different_content_not_grouped(self, tmp_path: Path) -> None:
        # Both exactly 8 bytes, different content: must NOT be duplicates.
        (tmp_path / "a.bin").write_bytes(b"aaaaaaaa")
        (tmp_path / "b.bin").write_bytes(b"bbbbbbbb")
        assert find_duplicates(tmp_path) == []

    def test_min_size_filters_small_files(self, tmp_path: Path) -> None:
        (tmp_path / "big1.dat").write_bytes(b"x" * 100)
        (tmp_path / "big2.dat").write_bytes(b"x" * 100)
        (tmp_path / "small1.dat").write_bytes(b"y")
        (tmp_path / "small2.dat").write_bytes(b"y")
        groups = find_duplicates(tmp_path, min_size=50)
        assert len(groups) == 1
        assert groups[0].size == 100
        assert find_duplicates(tmp_path, min_size=1000) == []

    def test_zero_byte_files_ignored_by_default(self, tmp_path: Path) -> None:
        (tmp_path / "e1").write_bytes(b"")
        (tmp_path / "e2").write_bytes(b"")
        assert find_duplicates(tmp_path) == []

    def test_excluded_dirs_not_searched(self, tmp_path: Path) -> None:
        content = b"dupe-content-123"
        (tmp_path / "keep1.txt").write_bytes(content)
        vendor = tmp_path / "node_modules"
        vendor.mkdir()
        (vendor / "keep2.txt").write_bytes(content)
        groups = find_duplicates(tmp_path, exclude_dirs={"node_modules"})
        assert groups == []

    def test_sorted_by_waste_descending(self, tmp_path: Path) -> None:
        (tmp_path / "b1").write_bytes(b"B" * 10)
        (tmp_path / "b2").write_bytes(b"B" * 10)
        (tmp_path / "b3").write_bytes(b"B" * 10)  # waste 20
        (tmp_path / "s1").write_bytes(b"S" * 50)
        (tmp_path / "s2").write_bytes(b"S" * 50)  # waste 50
        groups = find_duplicates(tmp_path)
        assert groups[0].waste >= groups[-1].waste

    def test_progress_callback_reports_counts(self, tmp_path: Path) -> None:
        for name in ("p1", "p2", "p3", "p4"):
            (tmp_path / name).write_bytes(b"progress-payload")
        calls: list[tuple[int, int]] = []
        find_duplicates(tmp_path, on_progress=lambda done, total: calls.append((done, total)))
        assert calls == [(1, 4), (2, 4), (3, 4), (4, 4)]

    def test_no_progress_calls_when_nothing_to_hash(self, tmp_path: Path) -> None:
        (tmp_path / "only.txt").write_bytes(b"unique")
        calls: list[tuple[int, int]] = []
        find_duplicates(tmp_path, on_progress=lambda done, total: calls.append((done, total)))
        assert calls == []

    def test_negative_min_size_rejected(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="min_size"):
            find_duplicates(tmp_path, min_size=-1)

    def test_algorithm_option(self, tmp_path: Path) -> None:
        (tmp_path / "m1").write_bytes(b"md5-me")
        (tmp_path / "m2").write_bytes(b"md5-me")
        group = find_duplicates(tmp_path, algorithm="md5")[0]
        assert len(group.hash) == 32  # md5 hex digest

    def test_json_serialization(self, dup_tree: Path) -> None:
        group = find_duplicates(dup_tree)[0]
        data = group.model_dump(mode="json")
        assert data["count"] == 3
        assert isinstance(data["paths"][0], str)


def test_duplicate_group_model() -> None:
    group = DuplicateGroup(hash="ab", size=10, paths=[Path("/a"), Path("/b")])
    assert group.count == 2
    assert group.waste == 10
