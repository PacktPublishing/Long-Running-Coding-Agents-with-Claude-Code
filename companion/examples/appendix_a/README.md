# Appendix A worksheets

These six YAML pairs are design worksheets, not native Claude configuration or a PatchPilot YAML interchange format. Each `templates/` file contains unresolved placeholders. Each `filled/` file is synthetic and names the actual consumer in its review material. No worksheet grants approval or supplies an accepted receipt.

| Artifact | Placeholder | Filled example | Consumer |
| --- | --- | --- | --- |
| Loop contract | [template](templates/loop-contract.yaml) | [filled](filled/loop-contract.yaml) | `TaskContract.from_json`; exercise extracts `inputs` into temporary JSON |
| Context manifest | [template](templates/context-manifest.yaml) | [filled](filled/context-manifest.yaml) | `ContextCompiler.compile`; manifest is output |
| Checkpoint | [template](templates/checkpoint.yaml) | [filled](filled/checkpoint.yaml) | `checkpoint.resume`; SQLite is runtime state |
| Evidence bundle | [template](templates/evidence-bundle.yaml) | [filled](filled/evidence-bundle.yaml) | `run_verifier` generates receipts; no bundle loader |
| Recovery policy | [template](templates/recovery-policy.yaml) | [filled](filled/recovery-policy.yaml) | Chapter 12 `recover`; synthetic labels and units |
| Graph definition | [template](templates/graph-definition.yaml) | [filled](filled/graph-definition.yaml) | `RepairGraph`; edges checked against Python, not loaded as configuration |

Copy [review-template.md](review-template.md) with the worksheets. `review`, `artifact_type`, `design_only`, `synthetic`, and the `inputs` wrapper are design-only. Evidence-bundle fields are also design-only. Context input strings are translated to datetime/enums explicitly; checkpoint strings become UTF-8 bytes. Graph `seconds` maps to the constructor, while `edges` is compared with the existing map. The recovery arguments map directly to the teaching function.

From the companion root, after `uv sync --frozen --dev --extra sdk`, run the exercise in the locked environment. `claude-agent-sdk` comes from the `sdk` extra pinned in `pyproject.toml` and `uv.lock`. PyYAML is not part of the lock, so the command adds the tested version with `--with`:

```sh
RUNS=$(mktemp -d "${TMPDIR:-/tmp}/patchpilot.XXXXXX")
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  uv run --frozen --extra sdk --with pyyaml==6.0.3 \
  python examples/appendix_a/exercise.py --output "$RUNS/appendix-a"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  uv run --frozen --extra sdk --with pyyaml==6.0.3 \
  python -O examples/appendix_a/exercise.py --output "$RUNS/appendix-a-optimized"
```

Do not substitute an unpinned `uv run --no-project --with claude-agent-sdk` environment. It can resolve a different SDK version than the one the lockfile records.

Output directories must be new. The SDK dependency supplies local permission-result types; the exercise never constructs a model client. Filesystem mutations and test execution occur in temporary copies. Successful exit means the explicit exercise checks passed. It does not validate arbitrary user-filled worksheets, certify a production deployment, or authenticate an approval.

`prepare.py` is a one-time provenance aid for the initial worksheets and refuses to overwrite existing files. Do not rerun it to edit a worksheet. Preserve generated execution results separately, including failure receipts and input hashes. `input_drift` must be empty for a source-bound run.
