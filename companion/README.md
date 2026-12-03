# PatchPilot: Chapters 1-17 and Appendices A-C

See the [repository guide](../README.md) for the chapter-to-file map, exact setup and exercise commands, expected failure outcomes, tested environment and fixture-versus-live-model boundaries.

Run all exercises from this directory. Quick start:

```bash
uv sync --frozen --dev
RUNS=$(mktemp -d "${TMPDIR:-/tmp}/patchpilot.XXXXXX")
PYTHONPATH=src uv run --frozen --with pyyaml==6.0.3 \
  --with claude-agent-sdk==0.2.163 \
  python -m pytest --cov=patchpilot --cov-fail-under=90 \
  --cov-report=term-missing --cov-report=json:"$RUNS/coverage.json" \
  --junitxml="$RUNS/tests.xml"
uv run --frozen python examples/chapter_02_04_demo.py
```

The full-coverage command adds PyYAML and the Claude SDK to uv's temporary environment; the development group alone does not install them. Use `python -m pytest` so tests run in that environment. Initial installation needs network access or a populated uv cache. JUnit and coverage JSON are written to `$RUNS`; the 90% threshold and all tests remain enabled.

The tests and demo require no model credentials or API spend. All chapters and appendices of the book and their shared dependencies are included. The coverage threshold measures this scoped package, not the standalone skill scripts or chapter demos. The Chapter 6 reader is a local POSIX fixture, not an MCP server; Chapter 7 skills are manually invoked and are not automatically loaded by Claude. See [implementation notes](docs/chapter-05-08-implementation-notes.md) for the observed same-user forgery limitation. See the unchanged publisher [LICENSE](../LICENSE).
