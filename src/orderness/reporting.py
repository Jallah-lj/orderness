"""Renderers for scan and duplicate reports (Rich tables, Markdown, JSON)."""

from __future__ import annotations

import io
import json
from collections import defaultdict

from rich import box
from rich.console import Console, Group, RenderableType
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from orderness.duplicates import DuplicateGroup
from orderness.operations import TransactionManifest
from orderness.organizer import MovePlan
from orderness.scanner import ScanResult
from orderness.utils import human_size, relative_display


def renderable_to_text(renderable: RenderableType, *, width: int = 100) -> str:
    """Render a Rich renderable to a plain (colorless) string."""
    buffer = io.StringIO()
    console = Console(file=buffer, width=width, no_color=True, force_terminal=False)
    console.print(renderable)
    return buffer.getvalue()


def _extension_sizes(result: ScanResult) -> dict[str, int]:
    sizes: dict[str, int] = defaultdict(int)
    for entry in result.files:
        sizes[entry.extension or "(none)"] += entry.size
    return dict(sizes)


def render_scan_table(result: ScanResult) -> RenderableType:
    """Build the Rich renderable shown by ``orderness scan`` / ``report``."""
    summary = Table(
        title=f"Orderness scan — {escape(str(result.root))}",
        show_header=False,
        box=box.SIMPLE,
        title_justify="left",
    )
    summary.add_column("Metric", style="cyan", no_wrap=True)
    summary.add_column("Value", justify="right")
    summary.add_row("Files", str(result.file_count))
    summary.add_row("Total size", human_size(result.total_size))
    summary.add_row("Empty directories", str(len(result.empty_dirs)))
    summary.add_row("Errors", str(len(result.errors)))

    ext_sizes = _extension_sizes(result)
    ext_table = Table(title="By extension", box=box.SIMPLE, title_justify="left")
    ext_table.add_column("Extension", style="cyan")
    ext_table.add_column("Count", justify="right")
    ext_table.add_column("Size", justify="right")
    ranked = sorted(result.by_extension.items(), key=lambda kv: (-kv[1], kv[0]))
    for extension, count in ranked:
        ext_table.add_row(escape(extension), str(count), human_size(ext_sizes.get(extension, 0)))

    parts: list[RenderableType] = [summary]

    if result.by_category:
        categories = Table(title="By category", box=box.SIMPLE, title_justify="left")
        categories.add_column("Category", style="cyan")
        categories.add_column("Count", justify="right")
        for category, count in result.by_category.items():
            categories.add_row(escape(category), str(count))
        parts.append(categories)

    parts.append(ext_table)

    if result.empty_dirs:
        empty = Table(
            title=f"Empty directories ({len(result.empty_dirs)})",
            box=box.SIMPLE,
            title_justify="left",
        )
        empty.add_column("Path", style="dim")
        for directory in result.empty_dirs[:20]:
            empty.add_row(escape(str(directory)))
        if len(result.empty_dirs) > 20:
            empty.add_row(f"... and {len(result.empty_dirs) - 20} more")
        parts.append(empty)

    if result.errors:
        errors = Table(title="Errors", box=box.SIMPLE, title_justify="left")
        errors.add_column("Detail", style="red")
        for message in result.errors[:20]:
            errors.add_row(escape(message))
        if len(result.errors) > 20:
            errors.add_row(f"... and {len(result.errors) - 20} more")
        parts.append(errors)

    return Group(*parts)


def render_duplicates_table(groups: list[DuplicateGroup]) -> RenderableType:
    """Build the Rich renderable shown by ``orderness duplicates``."""
    if not groups:
        return Text("No duplicate files found.", style="green")

    total_waste = sum(group.waste for group in groups)
    table = Table(
        title=f"{len(groups)} duplicate group(s) — {human_size(total_waste)} reclaimable",
        box=box.SIMPLE,
        title_justify="left",
    )
    table.add_column("#", style="cyan", no_wrap=True)
    table.add_column("Size", justify="right")
    table.add_column("Copies", justify="right")
    table.add_column("Files", overflow="fold")
    for index, group in enumerate(groups, start=1):
        paths = "\n".join(escape(str(p)) for p in group.paths)
        table.add_row(str(index), human_size(group.size), str(group.count), paths)
    return table


def scan_to_markdown(result: ScanResult) -> str:
    """Serialize a scan result as a Markdown document."""
    ext_sizes = _extension_sizes(result)
    lines = [
        "# Orderness scan report",
        "",
        f"- **Root:** `{result.root}`",
        f"- **Files:** {result.file_count}",
        f"- **Total size:** {human_size(result.total_size)}",
        f"- **Empty directories:** {len(result.empty_dirs)}",
        f"- **Errors:** {len(result.errors)}",
        "",
    ]
    if result.by_category:
        lines += ["## Categories", "", "| Category | Count |", "| --- | ---: |"]
        lines += [f"| {category} | {count} |" for category, count in result.by_category.items()]
        lines.append("")
    lines += [
        "## Extensions",
        "",
        "| Extension | Count | Size |",
        "| --- | ---: | ---: |",
    ]
    ranked = sorted(result.by_extension.items(), key=lambda kv: (-kv[1], kv[0]))
    for extension, count in ranked:
        size = human_size(ext_sizes.get(extension, 0))
        lines.append(f"| {extension} | {count} | {size} |")

    if result.empty_dirs:
        lines += ["", "## Empty directories", ""]
        lines += [f"- `{directory}`" for directory in result.empty_dirs]

    if result.errors:
        lines += ["", "## Errors", ""]
        lines += [f"- {message}" for message in result.errors]

    return "\n".join(lines) + "\n"


def scan_to_json(result: ScanResult) -> str:
    """Serialize a scan result as pretty-printed JSON."""
    # ASCII-escaped so redirected output survives legacy Windows code pages.
    return json.dumps(result.model_dump(mode="json"), indent=2)


def render_plan(plan: MovePlan) -> RenderableType:
    """Build the Rich renderable previewing an organize plan."""
    if not plan.actions:
        detail = f" — {len(plan.skipped)} file(s) already in place" if plan.skipped else ""
        return Text(f"Nothing to organize{detail}.", style="green")

    table = Table(
        title=f"Organize plan — {escape(str(plan.root))} ({len(plan.actions)} move(s))",
        box=box.SIMPLE,
        title_justify="left",
    )
    table.add_column("From", style="cyan", overflow="fold")
    table.add_column("To", overflow="fold")
    table.add_column("Note", style="yellow", no_wrap=True)
    for action in plan.actions:
        table.add_row(
            escape(relative_display(action.src, plan.root)),
            escape(relative_display(action.dest, plan.root)),
            "renamed (collision)" if action.renamed else "",
        )

    parts: list[RenderableType] = [table]
    if plan.skipped:
        skipped = Table(
            title=f"Already in place ({len(plan.skipped)})",
            box=box.SIMPLE,
            title_justify="left",
        )
        skipped.add_column("File", style="dim", overflow="fold")
        for line in plan.skipped[:10]:
            skipped.add_row(escape(line))
        if len(plan.skipped) > 10:
            skipped.add_row(f"... and {len(plan.skipped) - 10} more")
        parts.append(skipped)

    return Group(*parts)


def render_transactions(manifests: list[TransactionManifest]) -> RenderableType:
    """Build the Rich renderable listing transactions for ``undo --list``."""
    if not manifests:
        return Text("No transactions found.", style="dim")

    table = Table(title="Transactions", box=box.SIMPLE, title_justify="left")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("When")
    table.add_column("State")
    table.add_column("Moves", justify="right")
    for manifest in manifests:
        moves = sum(1 for entry in manifest.entries if entry.status == "done")
        when = manifest.created_at[:19].replace("T", " ")
        table.add_row(manifest.id, when, manifest.state, str(moves))
    return table
