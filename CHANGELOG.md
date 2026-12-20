# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-20

### Changed

- **`orderness organize` now moves only the files directly inside the folder you
  name.** Subfolders, such as code projects, stay whole. Use `--recursive` (`-r`)
  for the previous behaviour of flattening every subfolder.
- `orderness duplicates` skips files and folders it cannot read and lists them,
  instead of stopping at the first one.

### Added

- `Installers` category: `.exe`, `.msi`, `.iso`, `.dmg`, `.deb`, `.apk`, and more.
- More file types in the other categories, including `.csv`, `.epub`, `.html`,
  `.json`, `.yaml`, `.tiff`, and `.wmv`. A configuration file that lists its own
  categories is unaffected.

## [0.2.0] - 2026-12-20

### Changed

- **Renamed from FilePilot to Orderness.** Install `orderness` instead of
  `filepilot-cli`, and run `orderness` instead of `filepilot`.
- Settings and undo history now live in `~/.orderness/`, project settings in
  `.orderness.toml`, and the environment variables are `ORDERNESS_HOME` and
  `ORDERNESS_CONFIG`. Data from FilePilot is not carried over: undo any
  FilePilot runs you want reversed before switching, and copy
  `~/.filepilot/config.toml` across if you customized it.

## [0.1.2] - 2026-12-20

### Fixed

- Files and folders that Windows marks as hidden, such as `desktop.ini`, are now
  skipped like dotfiles unless `--include-hidden` is given.

## [0.1.1] - 2026-12-20

### Changed

- Package author is now listed as Jallah.

## [0.1.0] - 2026-12-20

### Added

- **`filepilot organize PATH`** — flatten files into categorized folders
  (`Images/`, `Documents/`, `Audio/`, `Video/`, `Archives/`, `Code/`, `Other/`)
  with `--dry-run` previews, interactive confirmation, collision-safe renaming
  (`name (1).ext`), and custom rules from configuration.
- **`filepilot scan PATH`** — recursive scan: file counts, sizes,
  per-category and per-extension breakdown, empty-directory detection, `--json` output.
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
- Crash recovery: an organize run cut short by a crash or power loss can still
  be undone, and an undo blocked by a conflict can be repeated.
- Safety guarantees: no silent overwrites, no silent deletes, permission
  errors reported per file without aborting the run, filesystem roots and
  FilePilot's own data refused, symlinks and junctions never followed.
- Quality infrastructure: Ruff (lint + format), mypy `--strict`, pytest with a
  ≥ 90% coverage gate, GitHub Actions CI matrix (Ubuntu/macOS/Windows ×
  Python 3.11–3.14), build validation, and a trusted-publishing release
  workflow.

[Unreleased]: https://github.com/Jallah-lj/orderness/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/Jallah-lj/orderness/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Jallah-lj/orderness/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/Jallah-lj/orderness/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/Jallah-lj/orderness/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Jallah-lj/orderness/releases/tag/v0.1.0
