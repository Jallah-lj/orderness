# Usage guide

> Full guide lands in milestone M6; this is the command reference skeleton.

## Global conventions

- Every command accepts `--help` with examples.
- Destructive operations prompt for confirmation; pass `--yes` to skip.
- `--dry-run` prints the complete plan without touching the filesystem.
- Exit codes: `0` success · `1` runtime error · `2` usage error · `3` config error.

## Commands

### `filepilot organize PATH`

Move files into categorized folders according to configuration rules.

### `filepilot scan PATH`

Recursive scan: file counts, total size, per-category breakdown, empty
directories.

### `filepilot duplicates PATH`

Group identical files by SHA-256 (size-prefiltered for speed).

### `filepilot report PATH`

Detailed report in `table`, `markdown`, or `json` format; `-o FILE` writes to
disk.

### `filepilot undo`

Reverse the most recent transaction, or a specific one via
`--transaction ID`. `--list` shows available transactions.

### `filepilot config`

`init` writes a starter `~/.filepilot/config.toml` · `show` prints the
effective (merged) configuration · `path` prints the config file location ·
`validate` checks the file for errors.

### `filepilot version`

Print the CLI version.
