# Examples

## demo-tree

A tiny messy folder for trying FilePilot without touching your real files:

```bash
filepilot scan examples/demo-tree
filepilot organize examples/demo-tree --dry-run
filepilot duplicates examples/demo-tree
filepilot organize examples/demo-tree        # then: filepilot undo
```

`notes.txt` and `clone-of-notes.txt` are byte-identical, so `duplicates`
finds exactly one group.

## filepilot.toml

Annotated example configuration covering `[general]`, `[[categories]]`, and
`[[rules]]`. Copy it to `~/.filepilot/config.toml` or start from scratch with
`filepilot config init`.
