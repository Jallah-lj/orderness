# FilePilot CLI

[![CI](https://github.com/Jallah-lj/filepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Jallah-lj/filepilot/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/Jallah-lj/filepilot/blob/main/LICENSE)

**FilePilot CLI** organizes messy folders for you — safely. It scans directories,
files everything into categorized folders by extension and custom rules, finds
true duplicates by SHA-256, produces detailed reports, and can undo anything it
did.

> **Naming:** distribution name `filepilot-cli` · command name `filepilot` ·
> import package `filepilot`.

## Features

- **Smart organization** — categorize images, documents, videos, audio,
  archives, code, and more; create category folders automatically; support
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
pip install filepilot-cli
# or, in an isolated environment:
pipx install filepilot-cli
```

Requires Python 3.11+.

## Quickstart

```bash
# Preview what would happen — touches nothing
filepilot organize ~/Downloads --dry-run

# Organize for real (asks for confirmation first)
filepilot organize ~/Downloads

# Inspect a directory tree
filepilot scan ~/Downloads

# Find true duplicates (SHA-256)
filepilot duplicates ~/Downloads

# Generate a report
filepilot report ~/Downloads --format markdown -o report.md

# Undo the last organize run
filepilot undo
```

## Example session

```console
$ filepilot scan ~/messy-folder
FilePilot scan — /tmp/tt

  Files                   6
  Total size          485 B
  Empty directories       0
  Errors                  0

By extension

  Extension   Count    Size
 ───────────────────────────
  .txt            3   179 B
  .jpg            1    61 B
  .pdf            1    67 B
  .py             1   178 B
```

```console
$ filepilot organize ~/messy-folder --dry-run
Organize plan — /tmp/tt (6 move(s))

  From                 To                             Note
 ──────────────────────────────────────────────────────────
  budget.pdf           Documents/budget.pdf
  clone-of-notes.txt   Documents/clone-of-notes.txt
  data/extra.txt       Documents/extra.txt
  holiday-photo.jpg    Images/holiday-photo.jpg
  notes.txt            Documents/notes.txt
  script.py            Code/script.py

Dry run — no files were moved.
```

```console
$ filepilot duplicates ~/messy-folder
1 duplicate group(s) — 70 B reclaimable

  #   Size   Copies   Files
 ────────────────────────────────────────────────
  1   70 B        2   /tmp/tt/clone-of-notes.txt
                      /tmp/tt/notes.txt
```

Real moves ask first, print a transaction id, and stay reversible:

```console
$ filepilot organize ~/messy-folder
…
Move 6 file(s)? y
Moved 6 file(s). Transaction 20261219T142231184213 — undo with: filepilot undo

$ filepilot undo
Undo transaction 20261219T142231184213 (6 move(s))? y
Restored 6 file(s).
Removed 3 empty folder(s) created by FilePilot.
```

## Commands

| Command | Description |
|---|---|
| `filepilot organize PATH` | Categorize files into folders (supports `--dry-run`) |
| `filepilot scan PATH` | Recursive scan: counts, sizes, empty directories |
| `filepilot duplicates PATH` | Find duplicate files by SHA-256 |
| `filepilot report PATH` | Detailed report (table / markdown / JSON) |
| `filepilot undo` | Reverse the last (or a selected) organize transaction |
| `filepilot config` | `init` / `show` / `path` / `validate` your config |
| `filepilot version` | Print the CLI version |

Run `filepilot <command> --help` for full options, or see the
[usage guide](https://github.com/Jallah-lj/filepilot/blob/main/docs/USAGE.md).

## Configuration

FilePilot reads `~/.filepilot/config.toml` (create it with
`filepilot config init`). A project-local `.filepilot.toml` and the
`FILEPILOT_CONFIG` environment variable are also supported.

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

1. **Plan first, execute second** — FilePilot builds a complete move plan
   before touching anything. `--dry-run` prints that plan and stops.
2. **No silent overwrites** — collisions are renamed (`report (1).pdf`),
   never replaced.
3. **No silent deletes** — ever.
4. **Every move is journaled** — a JSON transaction manifest is written
   before each move, so `filepilot undo` can always reverse the operation,
   even after a partial failure or a crash.

## Development

```bash
git clone https://github.com/Jallah-lj/filepilot.git
cd filepilot
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

ruff check .          # lint
ruff format .         # format
mypy                  # strict type checking
pytest                # tests + coverage
python -m build       # build sdist + wheel
twine check dist/*    # validate metadata
```

See [CONTRIBUTING.md](https://github.com/Jallah-lj/filepilot/blob/main/CONTRIBUTING.md) for guidelines and
[docs/ARCHITECTURE.md](https://github.com/Jallah-lj/filepilot/blob/main/docs/ARCHITECTURE.md) for the design.

## License

MIT — see [LICENSE](https://github.com/Jallah-lj/filepilot/blob/main/LICENSE).
