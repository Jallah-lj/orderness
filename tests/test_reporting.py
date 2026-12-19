"""Tests for report renderers (table text, Markdown, JSON)."""

from __future__ import annotations

import json
from pathlib import Path

from filepilot.reporting import (
    render_scan_table,
    renderable_to_text,
    scan_to_json,
    scan_to_markdown,
)
from filepilot.scanner import scan


class TestTable:
    def test_summary_rows_present(self, sample_tree: Path) -> None:
        text = renderable_to_text(
            render_scan_table(scan(sample_tree, exclude_dirs={"node_modules"}))
        )
        assert "Files" in text
        assert "4" in text
        assert "23 B" in text
        assert "By extension" in text
        assert ".png" in text

    def test_empty_dirs_section(self, sample_tree: Path) -> None:
        text = renderable_to_text(render_scan_table(scan(sample_tree)))
        assert "Empty directories" in text

    def test_no_ansi_codes(self, sample_tree: Path) -> None:
        text = renderable_to_text(render_scan_table(scan(sample_tree)))
        assert "\x1b[" not in text


class TestMarkdown:
    def test_structure(self, sample_tree: Path) -> None:
        md = scan_to_markdown(scan(sample_tree, exclude_dirs={"node_modules"}))
        assert md.startswith("# FilePilot scan report")
        assert "- **Files:** 4" in md
        assert "| .png | 1 | 5 B |" in md
        assert "## Empty directories" in md

    def test_json_key_names(self, sample_tree: Path) -> None:
        data = json.loads(scan_to_json(scan(sample_tree, exclude_dirs={"node_modules"})))
        assert data["file_count"] == 4
        assert data["total_size"] == 23
        assert data["by_extension"] == {".pdf": 1, ".png": 1, ".py": 1, ".txt": 1}
        assert isinstance(data["files"], list)
        assert data["root"]
