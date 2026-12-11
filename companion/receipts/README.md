# Receipts

This folder is not an output location. Your own verification runs do not write here.

The `patchpilot` CLI requires every `--run-dir` to resolve outside the worktree. A run directory inside the checkout, including this folder, is refused with `run directory must be outside the worktree`. This keeps receipts out of candidate diffs. It does not protect them from code running under the same user account.

Choose a fresh external directory for each run, for example:

```sh
RUNS="$(mktemp -d)"
uv run --frozen patchpilot replay --contract examples/pagination-contract.json \
  --actions examples/actions-complete.jsonl --run-dir "$RUNS/complete"
```

Keep the whole run directory, not only the terminal line. Any subfolders committed here are historical receipts from earlier releases. They explain earlier runs; only a new run bound to the current source can validate your checkout.
