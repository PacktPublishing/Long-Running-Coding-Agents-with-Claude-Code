# Implementation notes for the released Chapters 5–7

The filename is retained because Chapters 6–7 refer to it. Chapter 8 is not included in this code release. Earlier Chapter 5 evidence remains in `review/2026-10-23-ch05-v2/` at repository root.

## Chapter 6: reader and parser boundaries

The file reader validates identifiers for direct callers and for calls through the adapter. It opens an operator-selected root directory and then a relative issue filename through that directory descriptor. Root and final-component symlinks are refused; a regular-file check rejects directories and special files. Reads stop at `MAX_BYTES + 1`. The operator must control root ancestry and concurrent modification. These POSIX operations were tested on macOS; Windows behavior is not established.

The parser permits exactly `id`, `title` and `body`, binds the ID to the request, requires strings, and rejects selected control characters and duplicate JSON keys. Raw input is bounded at 8,192 bytes, the title at 160 characters and the body at 4,000 characters. Redacted canonical JSON uses sorted keys and ASCII escaping, then undergoes another byte-limit check because serialization can expand it.

The adapter rejects non-string operations before capability-set membership. Lists and dictionaries otherwise raise `TypeError` before the intended denial. The six invalid-operation cases in `tests/test_ch06_07_review.py` require `capability_denied`, zero attempts and no evidence; the test reader fails if invoked.

The adapter is a local fixture, not an MCP server or an OS sandbox. Neither status labels nor limited redaction authenticate issue text or provide complete data-loss prevention. Each cache belongs to one instance; it does not establish durable idempotency or a concurrency protocol.

## Chapter 7: trusted worker, not authenticated execution

Diagnosis reports caller-supplied evidence IDs; it does not run their tests. Verification executes the small declarative pagination candidate under a child process. Parent validation requires the candidate digest, the complete protected test-ID set and actual booleans.

The matching-digest regression first observes the real `unfiltered` worker's rejection. It then substitutes a zero-exit subprocess result with the correct digest and all checks true. The parent accepts that forged report. A passing regression records this false acceptance; it does not show that forgery was prevented. Same-user replacement of verifier code or its worker remains outside the protection established here.

The packages are manually invoked Python fixtures under `skills/`; they are not installed Claude skills. No live Claude invocation, automatic selection, hook enforcement, independent OS isolation or paid model call was tested.

## Current execution evidence

From `companion/` in the companion-code repository:

```sh
uv run --frozen pytest -ra
uv run --frozen pytest --cov=patchpilot --cov-report=term-missing
uv run --frozen pytest tests/test_ch06_07_review.py -ra
uv run --frozen python examples/chapter_06_demo.py
```

The integrated Chapters 1–7 release passed **365 tests**, with **95.83% statement coverage** for `patchpilot` under macOS and CPython 3.12.13. That coverage denominator excludes the standalone skill scripts; their execution tests are included but no script coverage percentage is claimed. The seven new boundary regressions passed. The separate author workspace returned **678 passed, 13 skipped**; those counts are not the scoped reader release's results. The skips concern optional Claude SDK paths.

The verifier CLI returned exit 0 for `accepted.json` and the expected exit 1 for `rejected.json` and `unfiltered.json`. The Chapter 7 demo and both complete Markdown heredoc exercises also ran successfully. Evidence, exact argv/cwd records and limitations are in `review/2026-10-23-ch06-07-v1/` at repository root. No result establishes live Claude behavior or secure operation against an actor controlling the same user account.
