<h1 align="center">
Long-Running Coding Agents with Claude Code, First Edition</h1>
<p align="center">This is the code repository for <a href ="https://www.packtpub.com/en-us/product/long-running-coding-agents-with-claude-code-first-edition/9781808817816"> Long-Running Coding Agents with Claude Code, First Edition</a>, published by Packt.
</p>

<h2 align="center">
Loop engineering for agents that verify their work, recover from failure and stay within budget
</h2>
<p align="center">
Thomas De Vos</p>

<p align="center">
  <a href="https://packt.link/free-ebook/9781808817816"><img width="32px" alt="Free PDF" title="Free PDF" src="https://cdn-icons-png.flaticon.com/512/4726/4726010.png"/></a>
 &#8287;&#8287;&#8287;&#8287;&#8287;
  <a href="https://packt.link/gbp/9781808817816"><img width="32px" alt="Graphic Bundle" title="Graphic Bundle" src="https://cdn-icons-png.flaticon.com/512/2659/2659360.png"/></a>
  &#8287;&#8287;&#8287;&#8287;&#8287;
   <a href="https://www.amazon.com/dp/1808817818/"><img width="32px" alt="Amazon" title="Get your copy" src="https://cdn-icons-png.flaticon.com/512/15466/15466027.png"/></a>
  &#8287;&#8287;&#8287;&#8287;&#8287;
</p>
<details open> 
  <summary><h2>About the book</summary>
<a href="https://www.packtpub.com/en-us/product/long-running-coding-agents-with-claude-code-first-edition/9781808817816">
<img src="https://content.packt.com/B42614/cover_image_small.jpg" alt="Long-Running Coding Agents with Claude Code, First Edition" height="256px" align="right">
</a>

Persistent AI agents need more than prompts and retries. They need explicit goals, inspectable state, trustworthy context, enforceable policies, independent verification, recovery paths, and clear human ownership. Loop Engineering with Claude Code shows how to design these controls as one coherent operating model.

You will start by defining an eight-field loop contract covering trigger, goal, context, action, verifier, state, policy, and stop condition. Through the cumulative PatchPilot case study, you will turn that contract into goal-based, time-based, and proactive Claude Code loops; add selective context retrieval, durable memory, tools and MCP, reusable skills, hooks, checkpoints, evals, and budget-aware recovery; then introduce specialised agents and programmatic orchestration with the Claude Agent SDK.

The final chapters show how to run loops as operational services, recognise when branching and approvals require an explicit graph, and establish ownership, rollout controls, telemetry, and governance. By the end, you will be able to design agent loops that record inspectable evidence for continuation, stopping, retries, recovery and escalation to a human.

</details>
<details open> 
  <summary><h2>Key learnings</summary>
<ul>

<li>Write an explicit eight-field contract for a Claude Code loop</li>

<li>Compile selective, inspectable context for each agent run</li>

<li>Design durable memory with provenance and poisoning defences</li>

<li>Secure tools, MCP access, permissions, and network boundaries</li>

<li>Build resumable state, checkpoints, and independent verification</li>

<li>Create eval suites and promote improvements without overfitting</li>

<li>Control retries, rollback, escalation, and autonomy budgets</li>

<li>Refactor complex loops into explicit, governable graphs</li>

</ul>

  </details>

<details open> 
  <summary><h2>Chapters</summary>
     <img src="https://cliply.co/wp-content/uploads/2020/02/372002150_DOCUMENTS_400px.gif" alt="Long-Running Coding Agents with Claude Code, First Edition" height="556px" align="right">
<ol>

  <li>The Engineer Moves Outside the Conversation</li>

  <li>Context Is Compiled at Runtime</li>

  <li>Build the Verification Boundary for a Bounded Claude Loop</li>

  <li>Persistent Memory Without a Junk Drawer</li>

  <li>Retrieving the Smallest Useful Context</li>

  <li>Bound Tools, MCP, and the Execution Environment</li>

  <li>Package Skills as Versioned Operating Procedures</li>

  <li>Enforcing Permissions with Hooks and Deterministic Gates</li>

  <li>Managing State, Creating Checkpoints, and Enabling Resumable Work</li>

  <li>Making Verification the Product</li>

  <li>Improving the Next Run with Evaluations and Feedback</li>

  <li>Recovery, budgets, and the economics of autonomy</li>

  <li>Splitting Work Across Specialized Agents and Isolated Worktrees</li>

  <li>Programming the Loop with the Claude Agent SDK</li>

  <li>Running Loops as a Supervised Service</li>

  <li>Recognizing When a Loop Becomes a Graph</li>

  <li>Building the Operating Model for Production Loops</li>

  <li>Appendix A: Loop Contract and Graph Templates</li>
  
  <li>Appendix B: PatchPilot Setup and Repository Map</li>
  
  <li>Appendix C: Mutable Claude Interfaces</li>

</ol>

</details>

<details open>
  <summary><h2>How to read this book</summary>
  Read the book as an engineering conversation. Each chapter takes one part of the loop, such ascontext, memory, permissions, or verification, and builds it into PatchPilot with code you canrun and inspect. Where a design choice depends on your own codebase, compare it with howyour team reviews and tests changes today.</br>
Claude Code and the Agent SDK change between releases, and many chapters record the dateof their sources. Treat the companion repository on GitHub as the living version of the codeand check it when a command or interface in the printed text no longer matches what youhave installed.</br>
The patterns are meant to travel. Once you understand why PatchPilot keeps its contract,evidence, and stop rules outside the conversation, you can adapt them to the repositories andreview process you already have.</br>
    
## Code overview
Companion code for **Chapters 1 to 17 and Appendices A to C**. This release contains the PatchPilot exercises for every chapter and appendix, with their shared dependencies.

The code in `companion/` is synchronised with the book's chapter text of December 2026. Latest full run, from `companion/` on macOS 26.5.2 with CPython 3.12.13: **833 passed, 4 skipped, 0 failed; 90.94% statement coverage** of the `patchpilot` package. The 4 skipped tests compare the code listings printed in the book with this code. They need the book manuscript, which is not part of this repository, and skip themselves when it is absent.

Chapters 8 to 9 review revision: **521 passed; 93.26% package statement coverage**. Run `uv run --frozen python examples/chapter_08_demo.py` and `uv run --frozen python examples/chapter_09_demo.py` from `companion/`. Receipt input bounds and immutable recovery inputs have negative regressions. Same-user report forgery, FIFO blocking, hostile filesystem races and live Claude integration remain outside the verified guarantees.

Chapters 10 to 11 review revision: **564 passed; 93.26% package statement coverage**, excluding standalone demos from that denominator. Exact-type evidence comparison rejects Boolean/integer and integer/float aliases. A matching-digest forged report still falsely passes the unauthenticated Chapter 10 consumer; its regression documents that limitation.

## Chapter guide

Paths below are relative to `companion/`, matching the book's `cd companion` commands.

| Chapter | Included exercises and files |
| --- | --- |
| 1 — The Engineer Moves Outside the Conversation | `examples/pagination-contract.json`, `src/patchpilot/contract.py`, `src/patchpilot/policy.py`, `fixtures/pagination/` and protected tenant-boundary acceptance tests |
| 2 — Context Is Compiled at Runtime | `src/patchpilot/context.py`, `src/patchpilot/provenance.py`, `fixtures/context/overloaded.json`, `examples/context-manifest.json`, `tests/test_context.py` |
| 3 — Build the Verification Boundary for a Bounded Claude Loop | `src/patchpilot/{cli,circuit,replay,events,verifier,handbook_junit,claude_adapter}.py`, `examples/actions-*.jsonl`, contract/verifier/replay/adapter tests and `tests/test_handbook_listings.py` |
| 4 — Persistent Memory Without a Junk Drawer | `src/patchpilot/memory.py`, `fixtures/memory/hostile-issue-comment.json`, `examples/memory-firewall.json`, `tests/test_memory.py`, `tests/test_memory_schema.py` |
| 5 — Retrieving the Smallest Useful Context | `src/patchpilot/retrieval.py`, `fixtures/retrieval/`, `examples/chapter_05_demo.py`, `tests/test_retrieval.py`, `tests/test_retrieval_review.py` |
| 6 — Bound Tools, MCP, and the Execution Environment | `src/patchpilot/issue_adapter.py`, `fixtures/tools/`, `examples/chapter_06_demo.py`, `tests/test_issue_adapter.py` |
| 7 — Package Skills as Versioned Operating Procedures | `skills/patchpilot-diagnose/`, `skills/patchpilot-verify/`, `examples/chapter_07_demo.py`, `tests/test_skills.py`, `tests/test_ch06_07_review.py` |
| 8 — Enforcing Permissions with Hooks and Deterministic Gates | `src/patchpilot/{gates,hook_adapter,hook_replay}.py`, `hooks/`, `fixtures/hooks/`, `examples/chapter_08_demo.py`, hook/gate regression tests |
| 9 — Managing State, Creating Checkpoints, and Enabling Resumable Work | `src/patchpilot/checkpoint.py`, `examples/chapter_09_demo.py`, checkpoint and Chapter 9 delivery tests |
| 10 — Making Verification the Product | `examples/chapter_10_demo.py`, `tests/test_verification_ladder.py`, `tests/test_ch10_11_review.py` |
| 11 — Improving the Next Run with Evaluations and Feedback | `examples/chapter_11_demo.py`, `tests/test_evaluation_feedback.py`, `tests/test_ch10_11_review.py` |
| 12 - Managing Recovery, Budgets, and the Economics ofAutonomy | `examples/chapter_12_demo.py`, `tests/test_recovery_budgets.py`, `tests/test_ch12_13_review.py` |
| 13 - Splitting Work Across Specialized Agents and Isolated Worktrees | `examples/chapter_13_demo.py`, `tests/test_isolated_work.py`, `tests/test_ch12_13_review.py` |
| 14 - Programming the Loop with the Claude Agent SDK | `src/patchpilot/{sdk_controller,sdk_service}.py`, `tests/test_sdk_controller.py` |
| 15 - Running Loops as a Supervised Service | `src/patchpilot/operational_service.py`, `tests/test_operational_service.py`, `tests/test_operational_corrections.py` |
| 16 - Recognizing When a Loop Becomes a Graph | `src/patchpilot/repair_graph.py`, `tests/test_repair_graph.py` |
| 17 - Building the Operating Model for Production Loops | `examples/chapter17/` (templates, worked examples, `validate.py` and its tests) |
| Appendix A - Loop Contract and Graph Templates | `examples/appendix_a/` (templates, worksheets, `exercise.py`, `prepare.py`) |
| Appendix B - PatchPilot Setup and Repository Map | the whole of `companion/`; see the repository map table in the appendix |
| Appendix C - Mutable Claude Interfaces | `pyproject.toml`, `uv.lock` and the compatibility and source probes in `appendix-c/` |

The shared package entry points, lockfile and focused regression tests support these exercises. The Chapter 6 reader is a local POSIX fixture, not an MCP server. Chapter 7 skills run manually; no automatic Claude loading or OS sandbox is claimed.

Chapters 6 to 7 review revision: **365 passed; 95.83% statement coverage** of `patchpilot` on macOS, CPython 3.12.13. Standalone skill scripts are executed by tests but excluded from that coverage denominator. See [implementation limits](companion/docs/chapter-05-08-implementation-notes.md).

From `companion/`:

```sh
uv run --frozen python examples/chapter_06_demo.py
uv run --frozen pytest tests/test_issue_adapter.py tests/test_skills.py tests/test_ch06_07_review.py -ra
uv run --frozen python skills/patchpilot-verify/scripts/verify.py skills/patchpilot-verify/fixtures/accepted.json
# Expected exit 1; run separately from shells that stop on nonzero exit:
uv run --frozen python skills/patchpilot-verify/scripts/verify.py skills/patchpilot-verify/fixtures/unfiltered.json
```

The forged matching-digest worker regression intentionally passes by observing false acceptance. It is evidence of a remaining trust boundary, not a forgery defense. For the Chapter 7 demo use a fresh external output directory.

## Setup and tests

Requirements: Git, Python **3.11+**, and [uv](https://docs.astral.sh/uv/). Clone this repository with an account that has access while it remains private:

```bash
git clone https://github.com/PacktPublishing/Loop-Engineering-with-Claude-Code.git
cd Loop-Engineering-with-Claude-Code/companion
uv sync --frozen --dev --extra sdk
RUNS=$(mktemp -d "${TMPDIR:-/tmp}/patchpilot.XXXXXX")
PYTHONPATH=src uv run --frozen --extra sdk --with pyyaml==6.0.3 \
  python -m pytest --cov=patchpilot --cov-fail-under=90 \
  --cov-report=term-missing --cov-report=json:"$RUNS/coverage.json" \
  --junitxml="$RUNS/tests.xml"
```

Chapter 5 review revision: validated on macOS, CPython 3.12.13: **265 tests passed; 95.58% statement coverage**. The 90% coverage gate applies only to the included package, not the full book's future code. Other operating systems and Python versions have not been verified for this release.

The full-coverage command takes `claude-agent-sdk` from the locked `sdk` extra in `pyproject.toml` and `uv.lock`, and adds PyYAML, which is not in the lock, to uv's temporary environment. The development group alone installs neither. Use `python -m pytest` so tests run in that environment. The SDK tests use local fixtures and need no model credentials. Initial installation needs network access or a populated uv cache. JUnit and coverage JSON are written to `$RUNS`; the 90% threshold and all tests remain enabled.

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

</details>
<details> 
  <summary><h2>Get to know the author</h2></summary>

_Thomas De Vos_ is a software engineer at heart and now a Principal AI Consultant, advisinglarge enterprises in financial services and in telecommunications, media and technology(TMT) on AI strategy and AI maturity. He is also a technical author and public speaker, andworks with some of the world's largest companies to deliver applications that run inproduction. He works closely with CIOs and other C-suite leaders, and in that work everysoftware change has to answer to operational risk, auditability, regulation and organizationalconstraints. He writes about enterprise AI, software modernization and the engineeringdiscipline needed to use powerful tools without giving up human judgment, focusing onchanges that stay reviewable, reproducible and safe to operate. Outside engineering, Princeinspires his creativity. Kung fu taught him self-discipline and the value of purposefulrepetition, the same habits that make AI engineering reliable. Training for an Ironman afterquitting smoking reinforced his belief in incremental progress. Traveling with his wife, Marilin,broadens his perspective on life.

</details>

<details> 
  <summary><h2>Other related books</h2></summary>
<ul>
  <li><a href="https://www.packtpub.com/en-us/product/claude-code-for-legacy-modernization-first-edition/9781808814334">Claude Code for Legacy Modernization, First Edition</a></li>
  <li><a href="https://www.packtpub.com/en-us/product/claude-code-beyond-the-prompt-first-edition/9781807782290">Claude Code Beyond the Prompt, First Edition</a></li>
 </ul>
</details>


## License

See the repository's publisher-provided [MIT LICENSE](LICENSE), copyright 2026 Packt. Its original contents are preserved unchanged.
