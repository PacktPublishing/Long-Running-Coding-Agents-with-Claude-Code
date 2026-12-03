# Loop Engineering with Claude Code

Companion code for **Chapters 1 to 17 and Appendices A to C**. This release contains the PatchPilot exercises for every chapter and appendix, with their shared dependencies.

The code in `companion/` is synchronised with the book's chapter text of December 2026. Latest full run, from `companion/` on Linux with CPython 3.12: **816 passed, 4 skipped; 90.77% statement coverage** of the `patchpilot` package. The 4 skipped tests compare the code listings printed in the book with this code. They need the book manuscript, which is not part of this repository, and skip themselves when it is absent.

Chapters 8–9 review revision: **521 passed; 93.26% package statement coverage**. See [review and executed evidence](review/2026-10-23-ch08-09-v1/REVIEW.md). Run `uv run --frozen python examples/chapter_08_demo.py` and `uv run --frozen python examples/chapter_09_demo.py` from `companion/`. Receipt input bounds and immutable recovery inputs have negative regressions. Same-user report forgery, FIFO blocking, hostile filesystem races and live Claude integration remain outside the verified guarantees.

Chapters 10–11 review revision: **564 passed; 93.26% package statement coverage**, excluding standalone demos from that denominator. See [review and evidence](review/2026-10-23-ch10-11-v1/REVIEW.md). Exact-type evidence comparison rejects Boolean/integer and integer/float aliases. A matching-digest forged report still falsely passes the unauthenticated Chapter 10 consumer; its regression documents that limitation.

## Chapter guide

Paths below are relative to `companion/`, matching the book's `cd companion` commands.

| Chapter | Included exercises and files |
| --- | --- |
| 1 — The engineer moves outside the conversation | `examples/pagination-contract.json`, `src/patchpilot/contract.py`, `src/patchpilot/policy.py`, `fixtures/pagination/` and protected tenant-boundary acceptance tests |
| 2 — Context is compiled at runtime | `src/patchpilot/context.py`, `src/patchpilot/provenance.py`, `fixtures/context/overloaded.json`, `examples/context-manifest.json`, `tests/test_context.py` |
| 3 — Build the first bounded Claude loop | `src/patchpilot/{cli,circuit,replay,events,verifier,handbook_junit,claude_adapter}.py`, `examples/actions-*.jsonl`, contract/verifier/replay/adapter tests and `tests/test_handbook_listings.py` |
| 4 — Persistent memory without a junk drawer | `src/patchpilot/memory.py`, `fixtures/memory/hostile-issue-comment.json`, `examples/memory-firewall.json`, `tests/test_memory.py`, `tests/test_memory_schema.py` |
| 5 — Retrieve the smallest useful context | `src/patchpilot/retrieval.py`, `fixtures/retrieval/`, `examples/chapter_05_demo.py`, `tests/test_retrieval.py`, `tests/test_retrieval_review.py` |
| 6 — Tool access is a privilege boundary | `src/patchpilot/issue_adapter.py`, `fixtures/tools/`, `examples/chapter_06_demo.py`, `tests/test_issue_adapter.py` |
| 7 — Skills are versioned operating procedures | `skills/patchpilot-diagnose/`, `skills/patchpilot-verify/`, `examples/chapter_07_demo.py`, `tests/test_skills.py`, `tests/test_ch06_07_review.py` |
| 8 — Hooks and deterministic gates | `src/patchpilot/{gates,hook_adapter,hook_replay}.py`, `hooks/`, `fixtures/hooks/`, `examples/chapter_08_demo.py`, hook/gate regression tests |
| 9 — State, checkpoints and resumable work | `src/patchpilot/checkpoint.py`, `examples/chapter_09_demo.py`, checkpoint and Chapter 9 delivery tests |
| 10 — Verification is the product | `examples/chapter_10_demo.py`, `tests/test_verification_ladder.py`, `tests/test_ch10_11_review.py` |
| 11 — Evals and feedback | `examples/chapter_11_demo.py`, `tests/test_evaluation_feedback.py`, `tests/test_ch10_11_review.py` |
| 12 - Recovery, budgets and the economics of autonomy | `examples/chapter_12_demo.py`, `tests/test_recovery_budgets.py`, `tests/test_ch12_13_review.py` |
| 13 - Specialised agents and isolated work | `examples/chapter_13_demo.py`, `tests/test_isolated_work.py`, `tests/test_ch12_13_review.py` |
| 14 - Program the loop with the Claude Agent SDK | `src/patchpilot/{sdk_controller,sdk_service}.py`, `tests/test_sdk_controller.py` |
| 15 - Run loops as an operational service | `src/patchpilot/operational_service.py`, `tests/test_operational_service.py`, `tests/test_operational_corrections.py` |
| 16 - Know when the loop has become a graph | `src/patchpilot/repair_graph.py`, `tests/test_repair_graph.py` |
| 17 - Build the production operating model | `examples/chapter17/` (templates, worked examples, `validate.py` and its tests) |
| Appendix A - Loop contract and graph templates | `examples/appendix_a/` (templates, worksheets, `exercise.py`, `prepare.py`) |
| Appendix B - Setup and repository map | the whole of `companion/`; see the repository map table in the appendix |
| Appendix C - Mutable Claude interfaces | `pyproject.toml`, `uv.lock` and the compatibility and source probes in `tests/` |

The shared package entry points, lockfile and focused regression tests support these exercises. The Chapter 6 reader is a local POSIX fixture, not an MCP server. Chapter 7 skills run manually; no automatic Claude loading or OS sandbox is claimed.

Chapters 6–7 review revision: **365 passed; 95.83% statement coverage** of `patchpilot` on macOS, CPython 3.12.13. Standalone skill scripts are executed by tests but excluded from that coverage denominator. See [review and evidence](review/2026-10-23-ch06-07-v1/REVIEW.md) and [implementation limits](companion/docs/chapter-05-08-implementation-notes.md). Earlier delivery receipts below remain historical and unchanged.

From `companion/`:

```sh
uv run --frozen python examples/chapter_06_demo.py
uv run --frozen pytest tests/test_issue_adapter.py tests/test_skills.py tests/test_ch06_07_review.py -ra
uv run --frozen python skills/patchpilot-verify/scripts/verify.py skills/patchpilot-verify/fixtures/accepted.json
# Expected exit 1; run separately from shells that stop on nonzero exit:
uv run --frozen python skills/patchpilot-verify/scripts/verify.py skills/patchpilot-verify/fixtures/unfiltered.json
```

The forged matching-digest worker regression intentionally passes by observing false acceptance. It is evidence of a remaining trust boundary, not a forgery defense. For the Chapter 7 demo use a fresh external output directory, as in the command recorded in the review's `RELEASE-TESTS.json`.

## Setup and tests

Requirements: Git, Python **3.11+**, and [uv](https://docs.astral.sh/uv/). Clone this repository with an account that has access while it remains private:

```bash
git clone https://github.com/PacktPublishing/Loop-Engineering-with-Claude-Code.git
cd Loop-Engineering-with-Claude-Code/companion
uv sync --frozen --dev
RUNS=$(mktemp -d "${TMPDIR:-/tmp}/patchpilot.XXXXXX")
PYTHONPATH=src uv run --frozen --with pyyaml==6.0.3 \
  --with claude-agent-sdk==0.2.163 \
  python -m pytest --cov=patchpilot --cov-fail-under=90 \
  --cov-report=term-missing --cov-report=json:"$RUNS/coverage.json" \
  --junitxml="$RUNS/tests.xml"
```

Chapter 5 review revision: validated on macOS, CPython 3.12.13: **265 tests passed; 95.58% statement coverage**. See [Chapter 5 acceptance evidence](review/2026-10-23-ch05-v2/README.md). The earlier [Chapters 1–4 receipt](review/2026-10-23-v1/README.md) remains unchanged. The 90% coverage gate applies only to the included package, not the full book's future code. Other operating systems and Python versions have not been verified for this release.

The full-coverage command adds PyYAML and the Claude SDK to uv's temporary environment; the development group alone does not install them. Use `python -m pytest` so tests run in that environment. The SDK tests use local fixtures and need no model credentials. Initial installation needs network access or a populated uv cache. JUnit and coverage JSON are written to `$RUNS`; the 90% threshold and all tests remain enabled.

## Run the local exercises

All following commands run from `companion/`. No API key, Claude subscription, model call or API spend is required. Initial dependency installation may download packages.

```bash
# Chapters 1 and 3: active tenant-safe keyset pagination (4 passed).
uv run --frozen pytest -q fixtures/pagination/tests/acceptance

# Deliberately unsafe offset baseline: EXPECTED exit 1, 4 failed tests.
PAGINATION_IMPLEMENTATION=offset-baseline \
  uv run --frozen pytest -q fixtures/pagination/tests/acceptance

# Chapters 2 and 4: regenerate the two checked-in deterministic JSON outputs.
uv run --frozen python examples/chapter_02_04_demo.py
uv run --frozen pytest -q tests/test_context.py tests/test_memory.py tests/test_memory_schema.py

# Use a fresh directory OUTSIDE the checkout for every run's evidence.
RUN_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/patchpilot-ch01-04.XXXXXX")"

# Chapter 5: bounded retrieval, no model call; expected ready and 318 whitespace units.
uv run --frozen python examples/chapter_05_demo.py --output "$RUN_ROOT/retrieval"
uv run --frozen pytest -q tests/test_retrieval.py tests/test_retrieval_review.py

# Chapter 3: run the real local test verifier; expected exit 0.
uv run --frozen patchpilot verify --contract examples/pagination-contract.json \
  --run-dir "$RUN_ROOT/verify"

# Finite inert trace completes; expected exit 0.
uv run --frozen patchpilot replay --contract examples/pagination-contract.json \
  --actions examples/actions-complete.jsonl --run-dir "$RUN_ROOT/complete"

# Repetition stop: EXPECTED exit 5 after two actions.
uv run --frozen patchpilot replay --contract examples/pagination-contract.json \
  --actions examples/actions-repeated.jsonl --run-dir "$RUN_ROOT/repeated"

# Iteration stop: EXPECTED exit 4 after four actions.
uv run --frozen patchpilot replay --contract examples/pagination-contract.json \
  --actions examples/actions-too-long.jsonl --run-dir "$RUN_ROOT/iterations"

# Clean checkout: expected exit 0, no changed paths.
uv run --frozen patchpilot check-diff --contract examples/pagination-contract.json --base HEAD
```

Run expected-failure commands individually if your shell stops on nonzero status. Inspect `$RUN_ROOT` for `events.jsonl`, `final-state.json` and verifier receipts. `check-diff` checks staged, unstaged and untracked candidate paths; protected tests override allowed paths. Deliberate changes outside the contract are rejected with exit 3.

## What the evidence establishes

- **Replay is inert.** It records supplied actions and enforces bounds; it never executes the described tools. Trace completion is not proof of a repository repair.
- **Verification runs local subprocesses.** The pagination contract requires all four protected acceptance test identities (two authorization cases and two cursor-mutation cases) in fresh JUnit evidence. A green process exit alone is not acceptance. The offset baseline is intentionally broken and must fail.
- **Context and memory are deterministic fixtures.** The compiler enforces supplied provenance labels, not source authentication. The memory firewall is in-memory admission/routing logic, not durable storage or authenticated approval infrastructure.
- **The Chapter 3 proposal adapter is fixture-tested only.** `claude_adapter.py` is included because the chapter describes it, but tests substitute a fake CLI transport and then run real local fixture checks. No live Claude repair is claimed. Its optional live API path is explicit opt-in and is not invoked by these commands. The CLI budget flag and an operator acknowledgement are not independent billing containment.
- **Receipts are integrity records, not a security sandbox.** Commands are shell-free argv arrays but remain executable programs. Inspect contracts before running them. External run directories and adjacent hashes do not prevent same-user tampering; stronger isolation and externally anchored authentication are separate integration work.

## License

See the repository's publisher-provided [MIT LICENSE](LICENSE), copyright 2026 Packt. Its original contents are preserved unchanged.
