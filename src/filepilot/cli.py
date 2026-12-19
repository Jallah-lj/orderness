"""FilePilot command-line interface.

Commands are deliberately thin: they parse arguments, load configuration,
call into the domain modules, and render output. All filesystem work happens
in the domain modules — never here.
"""

from __future__ import annotations

import io
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
)

from filepilot import __version__
from filepilot.configuration import (
    config_init,
    config_to_toml,
    default_config_path,
    find_config_file,
    load_config,
)
from filepilot.duplicates import find_duplicates
from filepilot.exceptions import FilePilotError, OperationError, UndoError
from filepilot.operations import (
    execute,
    get_transaction,
    latest_undoable,
    list_transactions,
    undo_transaction,
)
from filepilot.organizer import build_plan, count_categories
from filepilot.reporting import (
    render_duplicates_table,
    render_plan,
    render_scan_table,
    render_transactions,
    renderable_to_text,
    scan_to_json,
    scan_to_markdown,
)
from filepilot.scanner import scan as scan_directory

app = typer.Typer(
    help="FilePilot — intelligent file organization & management.",
    no_args_is_help=True,
    add_completion=False,
)

console = Console()
err_console = Console(stderr=True)


@contextmanager
def cli_errors() -> Iterator[None]:
    """Map :class:`FilePilotError` to a clean message + documented exit code."""
    try:
        yield
    except FilePilotError as exc:
        err_console.print(f"[bold red]error:[/bold red] {escape(str(exc))}")
        raise typer.Exit(code=exc.exit_code) from exc


@app.callback()
def _root() -> None:
    """Organize, scan, and deduplicate your files — safely."""


@app.command()
def version() -> None:
    """Print the FilePilot CLI version."""
    typer.echo(f"filepilot-cli {__version__}")


@app.command()
def scan(
    path: Path = typer.Argument(..., help="Directory to scan"),
    exclude: list[str] = typer.Option(
        [], "--exclude", "-e", help="Extra directory names to exclude (repeatable)"
    ),
    include_hidden: bool = typer.Option(
        False, "--include-hidden", help="Include hidden files and directories"
    ),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON instead of a table"),
) -> None:
    """Recursively scan PATH: file counts, sizes, and empty directories."""
    with cli_errors():
        config = load_config()
        excludes = set(config.general.exclude_dirs) | set(exclude)
        hidden = config.general.include_hidden or include_hidden

        if json_out:
            result = scan_directory(path, exclude_dirs=excludes, include_hidden=hidden)
            result.by_category = count_categories(result, config)
            typer.echo(scan_to_json(result))
            return

        with console.status("Scanning..."):
            result = scan_directory(path, exclude_dirs=excludes, include_hidden=hidden)
            result.by_category = count_categories(result, config)
        console.print(render_scan_table(result))


@app.command()
def report(
    path: Path = typer.Argument(..., help="Directory to report on"),
    fmt: str = typer.Option("table", "--format", help="Output format: table, markdown, or json"),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Write the report to a file instead of stdout"
    ),
    exclude: list[str] = typer.Option(
        [], "--exclude", "-e", help="Extra directory names to exclude (repeatable)"
    ),
    include_hidden: bool = typer.Option(
        False, "--include-hidden", help="Include hidden files and directories"
    ),
) -> None:
    """Generate a detailed scan report (table, markdown, or JSON)."""
    with cli_errors():
        if fmt not in {"table", "markdown", "json"}:
            raise typer.BadParameter(f"unsupported format {fmt!r}; choose table, markdown, or json")

        config = load_config()
        excludes = set(config.general.exclude_dirs) | set(exclude)
        hidden = config.general.include_hidden or include_hidden

        with console.status("Scanning..."):
            result = scan_directory(path, exclude_dirs=excludes, include_hidden=hidden)
            result.by_category = count_categories(result, config)

        if output is not None:
            if fmt == "table":
                text = renderable_to_text(render_scan_table(result))
            elif fmt == "markdown":
                text = scan_to_markdown(result)
            else:
                text = scan_to_json(result)
            target = output.expanduser()
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            except OSError as exc:
                raise OperationError(f"cannot write report to {target}: {exc}") from exc
            console.print(f"Report written to [bold]{escape(str(target))}[/bold]")
            return

        if fmt == "table":
            console.print(render_scan_table(result))
        elif fmt == "markdown":
            typer.echo(scan_to_markdown(result).rstrip("\n"))
        else:
            typer.echo(scan_to_json(result))


@app.command()
def duplicates(
    path: Path = typer.Argument(..., help="Directory to search for duplicate files"),
    min_size: int = typer.Option(
        1, "--min-size", min=0, help="Minimum file size in bytes (default 1)"
    ),
    exclude: list[str] = typer.Option(
        [], "--exclude", "-e", help="Extra directory names to exclude (repeatable)"
    ),
    include_hidden: bool = typer.Option(
        False, "--include-hidden", help="Include hidden files and directories"
    ),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON instead of a table"),
) -> None:
    """Find byte-identical files (size prefilter + SHA-256)."""
    with cli_errors():
        config = load_config()
        excludes = set(config.general.exclude_dirs) | set(exclude)
        hidden = config.general.include_hidden or include_hidden

        if json_out:
            groups = find_duplicates(
                path,
                min_size=min_size,
                exclude_dirs=excludes,
                include_hidden=hidden,
            )
            typer.echo(json.dumps([group.model_dump(mode="json") for group in groups], indent=2))
            return

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task_ids: list[TaskID] = []

            def tick(done: int, total: int) -> None:
                if not task_ids:
                    task_ids.append(progress.add_task("Hashing candidates", total=total))
                progress.update(task_ids[0], completed=done)

            groups = find_duplicates(
                path,
                min_size=min_size,
                exclude_dirs=excludes,
                include_hidden=hidden,
                on_progress=tick,
            )

        console.print(render_duplicates_table(groups))


@app.command()
def organize(
    path: Path = typer.Argument(..., help="Directory to organize"),
    dry_run: bool = typer.Option(
        False, "--dry-run", "-n", help="Preview the plan without moving anything"
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt"),
    exclude: list[str] = typer.Option(
        [], "--exclude", "-e", help="Extra directory names to exclude (repeatable)"
    ),
    include_hidden: bool = typer.Option(
        False, "--include-hidden", help="Include hidden files and directories"
    ),
) -> None:
    """Organize files into categorized folders (preview, confirm, undo)."""
    with cli_errors():
        config = load_config()
        excludes = set(config.general.exclude_dirs) | set(exclude)
        hidden = config.general.include_hidden or include_hidden

        with console.status("Planning..."):
            plan = build_plan(path, config, exclude_dirs=excludes, include_hidden=hidden)

        console.print(render_plan(plan))
        if not plan.actions:
            return

        if dry_run:
            console.print("[yellow]Dry run — no files were moved.[/yellow]")
            return

        if not yes:
            typer.confirm(f"Move {len(plan.actions)} file(s)?", abort=True)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Moving files", total=len(plan.actions))

            def tick(done: int, total: int) -> None:
                progress.update(task, completed=done, total=total)

            manifest = execute(plan, on_move=tick)

        moved = sum(1 for entry in manifest.entries if entry.status == "done")
        failed = [entry for entry in manifest.entries if entry.status == "failed"]
        if failed:
            console.print(f"[red]{len(failed)} file(s) failed to move:[/red]")
            for entry in failed[:10]:
                detail = escape(f"{entry.src}: {entry.error or 'unknown error'}")
                console.print(f"  [red]•[/red] {detail}")
        console.print(
            f"[green]Moved {moved} file(s).[/green] "
            f"Transaction [bold]{manifest.id}[/bold] — undo with: [bold]filepilot undo[/bold]"
        )
        if failed:
            raise typer.Exit(code=1)


@app.command()
def undo(
    transaction: str | None = typer.Option(
        None,
        "--transaction",
        "-t",
        help="Transaction ID or unique prefix (default: most recent)",
    ),
    list_only: bool = typer.Option(False, "--list", help="List transactions and exit"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt"),
) -> None:
    """Reverse a previous organize transaction."""
    with cli_errors():
        if list_only:
            console.print(render_transactions(list_transactions()))
            return

        manifest = get_transaction(transaction) if transaction is not None else latest_undoable()
        if manifest is None:
            raise UndoError("no transaction to undo")

        moves = sum(1 for entry in manifest.entries if entry.status == "done")
        if not yes:
            typer.confirm(f"Undo transaction {manifest.id} ({moves} move(s))?", abort=True)

        report = undo_transaction(manifest)
        console.print(f"[green]Restored {report.restored} file(s).[/green]")
        if report.conflicts:
            console.print(
                f"[yellow]{report.conflicts} conflict(s): original path reoccupied — "
                "left in place.[/yellow]"
            )
        if report.missing:
            console.print(f"[yellow]{report.missing} file(s) no longer found.[/yellow]")
        if report.failed:
            console.print(f"[red]{report.failed} file(s) could not be restored.[/red]")
        if report.dirs_removed:
            console.print(
                f"[dim]Removed {report.dirs_removed} empty folder(s) created by FilePilot.[/dim]"
            )
        if report.conflicts or report.failed:
            console.print(
                "Fix the cause, then run: [bold]filepilot undo "
                f"--transaction {report.transaction_id}[/bold]"
            )
            raise typer.Exit(code=1)
        console.print(f"[dim]Transaction {report.transaction_id} marked undone.[/dim]")


@app.command()
def config(
    action: str = typer.Argument("show", help="One of: init, show, path, validate"),
    file: Path | None = typer.Option(
        None, "--file", "-f", help="Use this config file instead of default discovery"
    ),
    force: bool = typer.Option(
        False, "--force", help="With init: overwrite an existing config file"
    ),
) -> None:
    """Initialize, display, locate, or validate the configuration."""
    with cli_errors():
        if action not in {"init", "show", "path", "validate"}:
            raise typer.BadParameter(
                f"unknown action {action!r}; choose init, show, path, or validate"
            )

        if action == "init":
            target = config_init(file, force=force)
            console.print(f"Wrote [bold]{escape(str(target))}[/bold]")
            console.print("[dim]Edit it, then run `filepilot config validate`.[/dim]")
        elif action == "path":
            source = find_config_file(file)
            if source is not None:
                typer.echo(str(source))
            elif file is not None:
                typer.echo(str(file.expanduser()))
            else:
                typer.echo(str(default_config_path()))
        elif action == "validate":
            validated = load_config(file)
            typer.echo(
                f"Configuration is valid "
                f"({len(validated.categories)} categories, {len(validated.rules)} rules)."
            )
        else:  # show
            source = find_config_file(file)
            effective = load_config(file)
            if source is not None:
                header = f"# source: {source}"
            else:
                header = "# source: built-in defaults (run `filepilot config init` to create one)"
            typer.echo(header + "\n" + config_to_toml(effective).rstrip("\n"))


def main() -> None:
    """Console-script entry point for the ``filepilot`` command."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            # Redirected output on Windows uses a legacy code page; a file name it
            # cannot encode must not crash the command.
            stream.reconfigure(errors="replace")
    app()
