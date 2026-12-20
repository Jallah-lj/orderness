# Orderness

[![CI](https://github.com/Jallah-lj/orderness/actions/workflows/ci.yml/badge.svg)](https://github.com/Jallah-lj/orderness/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/Jallah-lj/orderness/blob/main/LICENSE)

**Orderness** organizes messy folders for you — safely. It scans directories,
files everything into categorized folders by extension and custom rules, finds
true duplicates by SHA-256, produces detailed reports, and can undo anything it
did.

> Orderness was published as FilePilot (`filepilot-cli`) up to version 0.1.2.

## Features

- **Smart organization** — categorize images, documents, videos, audio,
  archives, installers, code, and more; create category folders automatically; support
  custom rules.
- **File scanner** — recursive scans with file counts, directory sizes,
  empty-directory detection, and detailed reports.
- **Duplicate detection** — size prefilter + SHA-256 hashing to find true
  duplicates, with progress indicators.
- **Safe by design** — never overwrites silently, dry-run mode everywhere,
  interactive confirmation before destructive actions, and full **undo**
  through a transaction manifest.
- **Configurable** — TOML configuration with custom categories, excluded
  directories, and user-defined organization rules.
- **Professional terminal UI** — Rich-powered tables, colors, progress bars,
  and clear error messages.

## Installation

```bash
pip install orderness
# or, in an isolated environment:
pipx install orderness
```

Requires Python 3.11+.

## Quickstart

```bash
# Preview what would happen — touches nothing
orderness organize ~/Downloads --dry-run

# Organize for real (asks for confirmation first; subfolders are left alone)
orderness organize ~/Downloads

# Inspect a directory tree
orderness scan ~/Downloads

# Find true duplicates (SHA-256)
orderness duplicates ~/Downloads

# Generate a report
orderness report ~/Downloads --format markdown -o report.md

# Undo the last organize run
orderness undo
```

## Example session

```console
$ orderness scan ~/messy-folder
Orderness scan — /tmp/tt

  Files                   6
  Total size          485 B
  Empty directories       0
  Errors                  0

By category

  Category    Count
 ───────────────────
  Documents       4
  Code            1
  Images          1

By extension

  Extension   Count    Size
 ───────────────────────────
  .txt            3   179 B
  .jpg            1    61 B
  .pdf            1    67 B
  .py             1   178 B
```

```console
$ orderness organize ~/messy-folder --dry-run
Organize plan — /tmp/tt (5 move(s))

  From                 To                             Note
 ──────────────────────────────────────────────────────────
  budget.pdf           Documents/budget.pdf
  clone-of-notes.txt   Documents/clone-of-notes.txt
  holiday-photo.jpg    Images/holiday-photo.jpg
  notes.txt            Documents/notes.txt
  script.py            Code/script.py

1 subfolder(s) left alone (--recursive would move their files too).
Dry run — no files were moved.
```

```console
$ orderness duplicates ~/messy-folder
1 duplicate group(s) — 70 B reclaimable

  #   Size   Copies   Files
 ────────────────────────────────────────────────
  1   70 B        2   /tmp/tt/clone-of-notes.txt
                      /tmp/tt/notes.txt
```

Real moves ask first, print a transaction id, and stay reversible:

```console
$ orderness organize ~/messy-folder
…
Move 5 file(s)? y
Moved 5 file(s). Transaction 20261219T142231184213 — undo with: orderness undo

$ orderness undo
Undo transaction 20261219T142231184213 (5 move(s))? y
Restored 5 file(s).
Removed 3 empty folder(s) created by Orderness.
```

## Commands

| Command | Description |
|---|---|
| `orderness organize PATH` | Categorize files into folders (supports `--dry-run`, `--recursive`) |
| `orderness scan PATH` | Recursive scan: counts, sizes, empty directories |
| `orderness duplicates PATH` | Find duplicate files by SHA-256 |
| `orderness report PATH` | Detailed report (table / markdown / JSON) |
| `orderness undo` | Reverse the last (or a selected) organize transaction |
| `orderness config` | `init` / `show` / `path` / `validate` your config |
| `orderness version` | Print the CLI version |

Run `orderness <command> --help` for full options, or see the
[usage guide](https://github.com/Jallah-lj/orderness/blob/main/docs/USAGE.md).

## Configuration

Orderness reads `~/.orderness/config.toml` (create it with
`orderness config init`). A project-local `.orderness.toml` and the
`ORDERNESS_CONFIG` environment variable are also supported.

```toml
[general]
exclude_dirs = [".git", "node_modules", ".venv", "__pycache__", ".cache"]
include_hidden = false

[[categories]]
name = "Images"
folder = "Images"
extensions = [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".heic"]
priority = 10

[[rules]]
match = "*.tar.gz"
target = "Archives"
priority = 100
enabled = true
```

## Safety model

1. **Plan first, execute second** — Orderness builds a complete move plan
   before touching anything. `--dry-run` prints that plan and stops.
2. **No silent overwrites** — collisions are renamed (`report (1).pdf`),
   never replaced.
3. **No silent deletes** — ever.
4. **Every move is journaled** — a JSON transaction manifest is written
   before each move, so `orderness undo` can always reverse the operation,
   even after a partial failure or a crash.

## Development

```bash
git clone https://github.com/Jallah-lj/orderness.git
cd orderness
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

ruff check .          # lint
ruff format .         # format
mypy                  # strict type checking
pytest                # tests + coverage
python -m build       # build sdist + wheel
twine check dist/*    # validate metadata
```

See [CONTRIBUTING.md](https://github.com/Jallah-lj/orderness/blob/main/CONTRIBUTING.md) for guidelines and
[docs/ARCHITECTURE.md](https://github.com/Jallah-lj/orderness/blob/main/docs/ARCHITECTURE.md) for the design.

## License

MIT — see [LICENSE](https://github.com/Jallah-lj/orderness/blob/main/LICENSE).
