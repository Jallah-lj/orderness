"""Tests for shared helpers in :mod:`orderness.utils`."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

from orderness.exceptions import PathValidationError, ReadError
from orderness.utils import (
    file_hash,
    human_size,
    is_case_insensitive_fs,
    relative_display,
    validate_directory,
)


class TestHumanSize:
    @pytest.mark.parametrize(
        ("num_bytes", "expected"),
        [
            (0, "0 B"),
            (1, "1 B"),
            (1023, "1023 B"),
            (1024, "1.0 KiB"),
            (1536, "1.5 KiB"),
            (1024**2, "1.0 MiB"),
            (1024**2 + 512 * 1024, "1.5 MiB"),
            (1024**3, "1.0 GiB"),
            (1024**4, "1.0 TiB"),
        ],
    )
    def test_known_values(self, num_bytes: int, expected: str) -> None:
        assert human_size(num_bytes) == expected

    def test_negative_rejected(self) -> None:
        with pytest.raises(ValueError, match="must be >= 0"):
            human_size(-1)


class TestValidateDirectory:
    def test_resolves_existing_directory(self, tmp_path: Path) -> None:
        assert validate_directory(tmp_path) == tmp_path.resolve()

    def test_expands_user(self) -> None:
        # ~ must at least resolve to an existing directory without raising
        result = validate_directory(Path("~"))
        assert result.is_dir()

    def test_missing_path(self, tmp_path: Path) -> None:
        with pytest.raises(PathValidationError, match="does not exist"):
            validate_directory(tmp_path / "nope")

    def test_file_instead_of_directory(self, tmp_path: Path) -> None:
        target = tmp_path / "a.txt"
        target.write_text("x", encoding="utf-8")
        with pytest.raises(PathValidationError, match="not a directory"):
            validate_directory(target)

    def test_refuses_filesystem_root(self, tmp_path: Path) -> None:
        root = Path(tmp_path.anchor)
        with pytest.raises(PathValidationError, match="filesystem root"):
            validate_directory(root)

    def test_label_appears_in_error(self, tmp_path: Path) -> None:
        with pytest.raises(PathValidationError, match="target does not exist"):
            validate_directory(tmp_path / "missing", label="target")


class TestFileHash:
    def test_known_vector(self, tmp_path: Path) -> None:
        target = tmp_path / "abc.bin"
        target.write_bytes(b"abc")
        expected = hashlib.sha256(b"abc").hexdigest()
        assert file_hash(target) == expected

    def test_streams_in_chunks(self, tmp_path: Path) -> None:
        payload = bytes(range(256)) * 64  # 16 KiB
        target = tmp_path / "data.bin"
        target.write_bytes(payload)
        assert file_hash(target, chunk_size=100) == hashlib.sha256(payload).hexdigest()

    def test_missing_file_raises_read_error(self, tmp_path: Path) -> None:
        with pytest.raises(ReadError, match="cannot read"):
            file_hash(tmp_path / "missing.bin")

    def test_md5_algorithm(self, tmp_path: Path) -> None:
        target = tmp_path / "abc.bin"
        target.write_bytes(b"abc")
        assert file_hash(target, algorithm="md5") == hashlib.md5(b"abc").hexdigest()


class TestCaseSensitivity:
    def test_probe_runs_without_error(self, tmp_path: Path) -> None:
        # On Linux CI this exercises the real probe; on Windows/macOS it
        # takes the platform short-circuit. Either way it must return bool.
        assert isinstance(is_case_insensitive_fs(tmp_path), bool)

    def test_posix_probe_reports_sensitive(self, tmp_path: Path) -> None:
        if sys.platform in {"win32", "darwin"}:
            pytest.skip("platform short-circuit")
        assert is_case_insensitive_fs(tmp_path) is False


class TestRelativeDisplay:
    def test_inside_root(self, tmp_path: Path) -> None:
        child = tmp_path / "sub" / "file.txt"
        assert relative_display(child, tmp_path) == str(Path("sub") / "file.txt")

    def test_outside_root(self, tmp_path: Path) -> None:
        other = Path("/elsewhere/file.txt")
        assert relative_display(other, tmp_path) == str(other)
