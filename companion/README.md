# PatchPilot: Chapters 1-17 and Appendices A-C

See the [repository guide](../README.md) for the chapter-to-file map, exact setup and exercise commands, expected failure outcomes, tested environment and fixture-versus-live-model boundaries.

Run all exercises from this directory. Quick start:

```bash
uv sync --frozen --dev --extra sdk
RUNS=$(mktemp -d "${TMPDIR:-/tmp}/patchpilot.XXXXXX")
PYTHONPATH=src uv run --frozen --extra sdk --with pyyaml==6.0.3 \
  python -m pytest --cov=patchpilot --cov-fail-under=90 \
  --cov-report=term-missing --cov-report=json:"$RUNS/coverage.json" \
  --junitxml="$RUNS/tests.xml"
uv run --frozen python examples/chapter_02_04_demo.py
```

The full-coverage command takes `claude-agent-sdk` from the locked `sdk` extra in `pyproject.toml` and `uv.lock`, and adds PyYAML, which is not in the lock, to uv's temporary environment. The development group alone installs neither. Use `python -m pytest` so tests run in that environment. Initial installation needs network access or a populated uv cache. JUnit and coverage JSON are written to `$RUNS`; the 90% threshold and all tests remain enabled.

The tests and demo require no model credentials or API spend. All chapters and appendices of the book and their shared dependencies are included. The coverage threshold measures this scoped package, not the standalone skill scripts or chapter demos. The Chapter 6 reader is a local POSIX fixture, not an MCP server; Chapter 7 skills are manually invoked and are not automatically loaded by Claude. See [implementation notes](docs/chapter-05-08-implementation-notes.md) for the observed same-user forgery limitation. See the unchanged publisher [LICENSE](../LICENSE).

The Appendix C probe tests in `appendix-c/` are standard-library `unittest` tests outside the pytest paths. They make no network requests. The version check also expects a `claude` CLI on `PATH`. Run them with a new output directory:

```bash
APPENDIX_C_CHECKOUT="$(cd .. && pwd)" APPENDIX_C_TEST_OUTPUT="$(mktemp -d)/out" \
  PYTHONDONTWRITEBYTECODE=1 uv run --frozen --extra sdk python appendix-c/test_appendix_c.py
```
