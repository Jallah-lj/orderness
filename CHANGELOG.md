# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **`filepilot organize PATH`** — flatten files into categorized folders
  (`Images/`, `Documents/`, `Audio/`, `Video/`, `Archives/`, `Code/`, `Other/`)
  with `--dry-run` previews, interactive confirmation, collision-safe renaming
  (`name (1).ext`), and custom rules from configuration.
- **`filepilot scan PATH`** — recursive scan: file counts, sizes,
  per-extension breakdown, empty-directory detection, `--json` output.
- **`filepilot duplicates PATH`** — true duplicate detection: size prefilter
  then SHA-256 hashing only where it matters, with progress indicators.
- **`filepilot report PATH`** — detailed reports as table, Markdown, or JSON
  (`--format`, `--output`).
- **`filepilot undo`** — reverse the last (or a selected) organize transaction;
  `--list` shows history. Write-ahead JSON transaction manifests with
  automatic rollback on unexpected failure; undo never overwrites a path that
  was reoccupied in the meantime.
- **`filepilot config`** — `init` / `show` / `path` / `validate` for TOML
  configuration (`~/.filepilot/config.toml`, project `.filepilot.toml`,
  `FILEPILOT_CONFIG`, `FILEPILOT_HOME`).
- **`filepilot version`**.
- Safety guarantees: no silent overwrites, no silent deletes, permission
  errors reported per file without aborting the run, filesystem roots refused.
- Quality infrastructure: Ruff (lint + format), mypy `--strict`, pytest with a
  ≥ 90% coverage gate, GitHub Actions CI matrix (Ubuntu/macOS/Windows ×
  Python 3.11–3.13), build validation, and a trusted-publishing release
  workflow (TestPyPI → PyPI).

<!-- ### Added / Changed / Fixed / Removed go here per release. -->
