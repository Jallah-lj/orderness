# Examples

## demo-tree

A tiny messy folder for trying Orderness without touching your real files:

```bash
orderness scan examples/demo-tree
orderness organize examples/demo-tree --dry-run
orderness duplicates examples/demo-tree
orderness organize examples/demo-tree        # then: orderness undo
```

`notes.txt` and `clone-of-notes.txt` are byte-identical, so `duplicates`
finds exactly one group.

## orderness.toml

Annotated example configuration covering `[general]`, `[[categories]]`, and
`[[rules]]`. Copy it to `~/.orderness/config.toml` or start from scratch with
`orderness config init`.
