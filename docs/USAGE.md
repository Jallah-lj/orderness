# Usage guide

## Conventions

- Every command accepts `--help`.
- `organize` and `undo` ask before moving anything; pass `--yes` (`-y`) to skip
  the prompt.
- Errors are written to stderr, so `--json` output can be piped safely.
- Exit codes: `0` success · `1` runtime error, declined prompt, or files that
  could not be moved or restored · `2` usage error · `3` configuration error.

`scan`, `report`, `duplicates`, and `organize` all take:

| Option | Meaning |
|---|---|
| `--exclude NAME`, `-e NAME` | Skip directories with this name (repeatable) |
| `--include-hidden` | Include hidden files: names starting with `.`, and files Windows marks as hidden |

Excluded names add to `general.exclude_dirs` from your configuration. Symlinks
and Windows junctions are never followed.

## `orderness organize PATH`

Moves the files directly inside `PATH` into category folders there. Subfolders
are left alone, so projects and albums stay whole, and running it twice is
harmless.

`--recursive` (`-r`) also empties every subfolder: `PATH/trip/a.jpg` becomes
`PATH/Images/a.jpg`. Do not use it on a folder that contains code projects.

```bash
orderness organize ~/Downloads --dry-run   # show the plan, move nothing
orderness organize ~/Downloads             # show the plan, ask, then move
```

If a name is taken, the file is renamed (`report (1).pdf`). Filesystem roots and
Orderness's own data directory are refused.

## `orderness undo`

Reverses the most recent `organize` run.

```bash
orderness undo --list                  # show history
orderness undo                         # reverse the newest run
orderness undo --transaction 20261219  # an ID, or any unique prefix
```

- A run cut short by a crash is listed as `in_progress` and can be undone.
- If something now occupies a file's original path, that file is left where it
  is and the command exits `1`. Move the blocking file away and undo again.

## `orderness scan PATH`

Shows file count, total size, counts per category and extension, empty
directories, and unreadable paths. `--json` prints the full result, including
every file.

## `orderness report PATH`

The same data as a document: `--format table`, `markdown`, or `json`. Use
`-o FILE` to write it to disk; an existing file there is replaced.

## `orderness duplicates PATH`

Lists files with identical content (compared by size, then SHA-256). It never
deletes anything. Files it cannot read, such as ones locked by another program,
are skipped and listed on stderr. `--min-size BYTES` ignores smaller files; `--json` prints the
groups.

## `orderness config [ACTION]`

| Action | Effect |
|---|---|
| `show` (default) | Print the effective configuration |
| `init` | Write a starter file (`--force` to overwrite) |
| `path` | Print which file is used |
| `validate` | Check the file for errors |

`--file FILE` targets a specific file. Otherwise the first match wins:

1. `$ORDERNESS_CONFIG`
2. `./.orderness.toml`
3. `~/.orderness/config.toml` (`$ORDERNESS_HOME/config.toml` if set)

Keys under `[general]` are merged over the defaults. `[[categories]]` and
`[[rules]]` replace the defaults, so list every category you want to keep. See
[`examples/orderness.toml`](../examples/orderness.toml).

## `orderness version`

Prints the version.
