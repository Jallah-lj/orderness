# Contributing to FilePilot CLI

Thanks for your interest in contributing! This document explains the workflow
and quality bar for changes.

## Development setup

```bash
git clone https://github.com/your-org/filepilot-cli.git
cd filepilot-cli
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Quality checks

All of these must pass before a PR is merged (CI runs them on Linux, macOS,
and Windows × Python 3.11–3.13):

```bash
ruff check .            # lint
ruff format --check .   # formatting
mypy                    # strict type checking
pytest                  # tests (coverage target: ≥ 90%)
```

## Guidelines

- **Test first where practical.** File-safety logic (collisions, undo,
  dry-run) is test-driven by design — add tests before changing it.
- **Type hints everywhere.** The package is `mypy --strict` clean.
- **Never break the safety invariants** documented in
  `docs/ARCHITECTURE.md`: no silent overwrites, no silent deletes, all
  filesystem mutations go through `operations.py`.
- **Keep dependencies minimal.** Runtime deps are `typer`, `rich`,
  `pydantic`, `tomli-w`. Propose new ones in an issue first.
- **One concern per PR.** Small, reviewable changes beat large ones.

## Pull request process

1. Open an issue describing the change (bug or feature) for non-trivial work.
2. Branch from `main`: `git checkout -b feature/short-description`.
3. Implement + tests + docs as needed.
4. Run the full quality gate above.
5. Open a PR with a clear description, linked issue, and notes on testing.

## Reporting bugs

Use [GitHub Issues](https://github.com/your-org/filepilot-cli/issues) with the
bug template. For security issues, see [SECURITY.md](SECURITY.md) — do **not**
open a public issue.

## Release process (maintainers)

1. Update `CHANGELOG.md` and `src/filepilot/__init__.py` version.
2. Tag `vX.Y.Z` — CI builds and publishes via PyPA trusted publishing
   (TestPyPI rehearsal first for minor/major releases).
