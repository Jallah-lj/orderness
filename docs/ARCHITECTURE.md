# FilePilot CLI — Architecture & Implementation Roadmap

> Status: M0–M5 implemented (all seven commands working, tests green);
> M6–M7 = hardening, docs, and release preparation (this document is the
> canonical design reference).
> Decision log: distribution name settled as `filepilot-cli` (see §9, D4).

## 1. Overview

FilePilot CLI is a cross-platform Python 3.11+ command-line tool that organizes,
scans, deduplicates, and reports on files — safely. The guiding principles are:

1. **Plan/execute separation** — no filesystem mutation until a plan is built,
   validated, and confirmed.
2. **Never surprise the user** — no silent overwrites, no silent deletes,
   dry-run everywhere, confirmation before destructive actions.
3. **Small dependency footprint** — `typer`, `rich`, `pydantic` v2, `tomli-w`
   (all pure-Python); everything else is stdlib (`tomllib`, `pathlib`, `shutil`,
   `hashlib`).
4. **One module owns side effects** — only `operations.py` writes to disk.
5. **Cross-platform first** — pathlib-only, case-insensitive collision checks
   where the platform requires it, no shell invocation.

## 2. Package layout

```
filepilot/                        # repo root
├── pyproject.toml                # Hatchling backend, PEP 621 metadata
├── README.md
├── LICENSE                       # MIT
├── CHANGELOG.md                  # Keep a Changelog format
├── CONTRIBUTING.md
├── SECURITY.md
├── .gitignore
├── src/
│   └── filepilot/
│       ├── __init__.py           # __version__, public re-exports
│       ├── cli.py                # Typer app + commands (thin)
│       ├── organizer.py          # classification + plan building (pure)
│       ├── scanner.py            # recursive scan (read-only)
│       ├── duplicates.py         # SHA-256 duplicate detection (read-only)
│       ├── reporting.py          # Rich / Markdown / JSON renderers
│       ├── configuration.py      # Pydantic models + TOML I/O
│       ├── operations.py         # THE ONLY MODULE THAT MUTATES THE FS
│       ├── exceptions.py         # error hierarchy
│       └── utils.py              # path validation, sizes, hashing helpers
├── tests/
│   ├── conftest.py               # shared fixtures (tmp trees, sample files)
│   ├── test_cli.py
│   ├── test_organizer.py
│   ├── test_scanner.py
│   ├── test_duplicates.py
│   ├── test_operations.py
│   ├── test_configuration.py
│   └── test_reporting.py
├── docs/
│   ├── ARCHITECTURE.md           # this file (canonical copy lives at repo root docs/)
│   └── USAGE.md
├── examples/
│   ├── filepilot.toml            # annotated example config
│   └── demo-tree/                # tiny fixture tree for screenshots
└── .github/
    ├── workflows/
    │   ├── ci.yml                # lint + typecheck + test matrix + build
    │   └── release.yml           # tag → build → TestPyPI/PyPI trusted publishing
    └── PULL_REQUEST_TEMPLATE.md
```

## 3. Data flow

```
user → cli.py
         ├─ load config (configuration.py)          [read-only]
         ├─ build PLAN (organizer/scanner/duplicates) [pure]
         ├─ if --dry-run: render plan (reporting.py) and exit 0
         ├─ rich confirm (unless --yes / non-destructive)
         └─ operations.execute(plan)
                ├─ resolve collisions (rename, never overwrite)
                ├─ shutil.move per action (metadata-preserving, cross-device safe)
                ├─ write transaction manifest → ~/.filepilot/transactions/<id>.json
                └─ on mid-run failure: roll back completed actions, report clearly
```

`filepilot undo` reads the manifest (newest, or `--transaction ID`), reverses
the recorded moves, and marks the manifest `undone`.

## 4. Core data models (Pydantic v2)

| Model | Fields (summary) |
|---|---|
| `Category` | `name`, `folder`, `extensions: set[str]`, `priority: int` |
| `OrgRule` | `match` (glob or ext list), `target: str`, `priority`, `enabled` |
| `AppConfig` | `categories: list[Category]`, `rules: list[OrgRule]`, `exclude_dirs: set[str]`, `hash_algorithm` |
| `FileEntry` | `path`, `size`, `mtime`, `extension`, `category?` |
| `ScanResult` | `root`, `files: list[FileEntry]`, `file_count`, `total_size`, `empty_dirs`, `by_category` |
| `DuplicateGroup` | `size`, `hash`, `paths: list[Path]`, `waste: int` |
| `MoveAction` | `src`, `dest`, `reason` |
| `MovePlan` | `actions: list[MoveAction]`, `skipped`, `collisions_resolved`, `root` |
| `TransactionManifest` | `id`, `timestamp`, `cwd`, `entries: [{src, dest, status}]`, `state` |

## 5. Module responsibilities

- **`cli.py`** — Typer app; seven commands; maps exceptions → exit codes
  (`0` ok, `1` runtime, `2` usage/typer default, `3` config); Rich tables and
  progress bars; confirmation prompts. No business logic.
- **`configuration.py`** — defaults + user TOML (`~/.filepilot/config.toml`,
  overridable by `FILEPILOT_CONFIG` env var and per-project `.filepilot.toml`);
  `tomllib` for reading, `tomli-w` for `filepilot config init`; full validation
  via Pydantic; `config show|init|path|validate` support.
- **`organizer.py`** — classification chain: explicit rule match (by priority)
  → category extension map → `other`. Produces `MovePlan` only.
- **`scanner.py`** — iterative (stack-based) recursive walk; respects
  `exclude_dirs` and hidden-file policy; detects empty dirs; aggregates sizes
  and per-category counts.
- **`duplicates.py`** — two-phase: group by size, SHA-256 only within
  size-colliding groups (never hashes singletons); Rich progress; optional
  `--json`.
- **`reporting.py`** — single place that formats output: Rich tables for scan,
  duplicate groups, plan preview; Markdown/JSON export for `report`.
- **`operations.py`** — `execute(plan)`, `undo(transaction)`; collision
  resolution (`name (1).ext`, case-folded on Windows/macOS via `os.path.normcase`);
  per-file `PermissionError`/`OSError` → warning + continue (recorded in
  manifest as `failed`); mid-run failure triggers reverse-rollforward of
  completed moves; manifest written incrementally so a crash never loses undo
  data.
- **`exceptions.py`** — `FilePilotError` → `ConfigError`, `PathValidationError`,
  `CollisionError`, `PlanError`, `OperationError`, `UndoError`.
- **`utils.py`** — `human_size()`, `validate_path()`, `file_hash()`
  (chunked, 1 MiB blocks), `is_case_insensitive_fs()`, stable sorting helpers.

## 6. CLI surface

```
filepilot organize PATH [--dry-run] [--yes] [--exclude ...] [--include-hidden]
filepilot scan      PATH [--exclude ...] [--json]
filepilot duplicates PATH [--min-size SIZE] [--json]
filepilot report    PATH [--format table|markdown|json] [-o FILE]
filepilot undo      [--list] [--transaction ID] [--yes]
filepilot config    [init|show|path|validate]
filepilot version
```

Every command supports `--help` with examples. Global `--verbose/--quiet`.

## 7. Configuration schema (TOML)

```toml
# ~/.filepilot/config.toml
[general]
exclude_dirs = [".git", "node_modules", ".venv", "__pycache__", ".cache"]
include_hidden = false

[[categories]]
name = "Images"
folder = "Images"
extensions = [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".heic"]
priority = 10

[[rules]]
match = "*.tar.gz"          # glob, checked before category extensions
target = "Archives"
priority = 100
enabled = true
```

Defaults ship built-in; user config deep-merges over them.

## 8. Testing & quality strategy

- **Unit tests** for pure logic (classification, collision naming, size
  formatting, config merging) — fast, no I/O.
- **Integration tests** on `tmp_path` fixture trees for scanner, duplicates,
  organizer, operations (including permission-denied via `chmod 0o000`, skipped
  on Windows).
- **CLI tests** via `typer.testing.CliRunner` covering happy path, `--dry-run`,
  collision scenarios, undo, bad paths, `--help`.
- **Coverage gate**: `--cov=filepilot --cov-fail-under=90` in CI.
- **Lint/format**: Ruff (`check` + `format`). **Types**: mypy `--strict` on
  `src/`.
- **CI matrix**: Ubuntu / macOS / Windows × Python 3.11 / 3.12 / 3.13.
- **Release validation**: `python -m build` → `twine check` → install wheel in
  a *clean* venv → exercise every command → TestPyPI dry run before PyPI.

## 9. Decision log

| # | Decision | Status |
|---|---|---|
| D1 | Build backend: **Hatchling** (PEP 517/621, standards-compliant) | ✅ decided |
| D2 | Python floor: **3.11** (gives stdlib `tomllib`) | ✅ decided |
| D3 | Import package name: `filepilot` | ✅ decided |
| D4 | **PyPI distribution name**: `filepilot` is TAKEN (existing unrelated project, verified 2026-12-19). Chosen: **`filepilot-cli`** (availability verified via PyPI JSON API). Import package `filepilot`, console command `filepilot` | ✅ decided |
| D5 | Undo storage: `~/.filepilot/transactions/<uuid>.json`, newest-first; `FILEPILOT_HOME` env override | ✅ decided |
| D6 | Config write: `tomli-w` (tiny, pure-Python) rather than hand-rolled TOML emission | ✅ decided |
| D7 | Duplicate detection: size prefilter → SHA-256 only within size groups | ✅ decided |
| D8 | No auto-publish: release.yml uses PyPA **trusted publishing** on `v*` tags; TestPyPI rehearsal first | ✅ decided |
| D9 | **Organize mode: flatten into root category folders** (user decision 2026-12-19). Category folders are created directly under the target root; nested structure is not preserved; files already in their category folder are skipped, which makes organize idempotent | ✅ decided |

## 10. Roadmap (milestones & acceptance gates)

| M | Scope | Gate |
|---|---|---|
| **M0** | Scaffolding: pyproject (Hatchling), src layout, ruff + mypy config, CI skeleton, README/LICENSE/CHANGELOG/CONTRIBUTING/SECURITY/.gitignore stubs | `ruff check`, `ruff format --check`, `mypy` pass |
| **M1** | `exceptions.py`, `utils.py`, `configuration.py` + tests | config round-trip & validation tests green |
| **M2** | `scanner.py`, `reporting.py` + `scan`/`report` commands (partial CLI) | fixture-tree integration tests green |
| **M3** | `duplicates.py` + `duplicates` command | hash-grouping tests green (incl. same-size-different-content) |
| **M4** | `organizer.py`, `operations.py` — plan building, dry-run, collision handling, manifest, undo | TDD suite green: collisions, undo, permission errors, mid-run rollback |
| **M5** | Full CLI wiring: all 7 commands, progress bars, confirmations, exit codes | `CliRunner` tests green for every command |
| **M6** | Hardening: coverage ≥ 90%, README with terminal demos, docs complete | full suite + coverage gate green |
| **M7** | Release: build, twine check, clean-venv install, TestPyPI, trusted-publishing workflow, tag v0.1.0 | verified install + every command works in clean venv |

Each milestone lands with its tests; the suite is run after every milestone.
Never a big-bang untested codebase.

## 11. Security notes

- No `shell=True`, no eval/exec, no network access at runtime.
- Paths canonicalized (`resolve()`) before validation; refuse to operate on
  filesystem roots (`/`, `C:\`) and on the config/transaction directories.
- Manifests are plain JSON written with `os.replace` (atomic) — a partial write
  can never corrupt an existing manifest.
- Never delete user data; the only "delete-like" operation is a move, and every
  move is recorded before it happens (write-ahead manifest).
- `SECURITY.md` documents private vulnerability reporting.
