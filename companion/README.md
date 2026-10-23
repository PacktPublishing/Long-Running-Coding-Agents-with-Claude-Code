# PatchPilot: Chapters 1–11

See the [repository guide](../README.md) for the chapter-to-file map, exact setup and exercise commands, expected failure outcomes, tested environment and fixture-versus-live-model boundaries.

Run all exercises from this directory. Quick start:

```bash
uv sync --frozen --dev
uv run --frozen pytest -ra
uv run --frozen pytest --cov=patchpilot --cov-report=term-missing
uv run --frozen python examples/chapter_02_04_demo.py
```

The tests and demo require no model credentials or API spend. Only Chapters 1–11 and their shared dependencies are included. The coverage threshold measures this scoped package, not the standalone skill scripts or chapter demos. The Chapter 6 reader is a local POSIX fixture, not an MCP server; Chapter 7 skills are manually invoked and are not automatically loaded by Claude. See [implementation notes](docs/chapter-05-08-implementation-notes.md) for the observed same-user forgery limitation. See the unchanged publisher [LICENSE](../LICENSE).
