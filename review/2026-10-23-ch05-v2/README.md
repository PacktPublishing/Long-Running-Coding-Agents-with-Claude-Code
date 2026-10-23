# Chapter 5 correction and verification record

## Scope

This batch completes Chapter 5 only. Chapters 1–4 and their prior delivery remain unchanged. Chapters 6–17 have not completed this review. The Word file is an author-source correction candidate, not publisher proof approval.

The whole Chapter 5 prose was read, including exercises, limitations, key takeaways and sources. Changes retain technical detail and citations: explicit required-evidence reservation replaces the old ranking bonus; the cost example is 318 whitespace units; the test path includes the new regression file; lexical matching now correctly explains set intersection (repetition adds no score); generic transitions were replaced with concrete instructions. The inherited editorial-version footer was removed without removing the page-number field.

No original Chapter 5 reviewer threads were supplied in this batch. No reviewer comments, identities, mentions or resolutions were invented.

## Reviewer-lesson application matrix

| Lesson transferred from Chapters 1–4 | Chapter 5 disposition and evidence |
| --- | --- |
| Implement the claimed control rather than merely describe it | `ContextItem.required` reserves capacity before optional ranking. Insufficient required capacity produces an empty blocked package. |
| Demonstrate failure as well as success | The old 1,000-point bonus loses to a 400-term distractor; the new regression rejects that policy. Ready, one-unit-budget and missing-edge manuscript executions return 0, 2 and 2. Blocked cases write no prompt. |
| Reader-owned artifact | The exact printed Python listing creates a reader-owned map, manifest, prompt and spill store. Both author tree and actual scoped release execute it. |
| Preserve provenance and least trust | Origin, safe-path and source-digest admission precede ranking; issue-origin bodies are not read. Digests identify bytes, not authors. |
| Bound verifier claims | Ready means required IDs survived selection, not excerpt adequacy or successful repair. The map and storage roots are operator-trusted; same-user replacement and hostile concurrent filesystem mutation are outside this boundary. |
| Report measurements honestly | Demo selects implementation, dependency and acceptance; denies issue; records 318 whitespace units, not provider tokens. Fixture relevance labels are not repository-wide retrieval quality. |
| Keep integration claims separate | No live Claude call, paid API use, live hook integration or production retention service was tested. |

## Executed verification

From the author companion: `uv run --frozen pytest -o addopts= -q -p no:cacheprovider` passed 671 tests, skipped 13 (saved v1 evidence). Retrieval selectors passed 31 tests. The deliberately restored old bonus failed its new regression as expected; this is a demonstrated defect, not a passing test.

From the actual Chapters 1–5 release companion:

- `uv run --frozen pytest -ra -p no:cacheprovider`: 265 passed.
- `uv run --frozen pytest --cov=patchpilot --cov-report=term-missing -p no:cacheprovider`: 265 passed; 95.58% coverage, above the unchanged 90% gate.
- `uv run --frozen python examples/chapter_05_demo.py --output <external-output>`: ready, 318 whitespace units.
- Exact manuscript listing at budgets 1000 and 1: exit 0 and exit 2 respectively; only ready writes prompt.txt.
- Same listing with the declared dependency edge removed: exit 2, missing dependency, no prompt.txt.

`RELEASE-TESTS.json` records the executed argv and statuses; accompanying logs and JUnit retain results.

## Word and PDF QA

All seven fenced listings match Word text exactly, including line breaks. All 175 paragraphs survive the 12-page PDF in order after removing only the exact running header and page folios. All XML parses; the DOCX package validator returned `ok: true` with no issues. The 18 nonbody/nonfooter package parts are byte-preserved, including styles and figures.

All 12 rendered pages were visually inspected in six page pairs. No clipping, overlapping text, damaged figure, or stranded heading was established. A suspected page-12 callout clip was checked again on its full-page image and disproved: the final line is present. A two-line paragraph continuation across pages 3–4 is retained; it is readable and is not lost content. Figure labels and inline path styling retain the source typography. Native Microsoft Word UI rendering has not been tested.

The initial text comparison mistakenly included a running page number inside a split paragraph. The checker was corrected to remove that exact page's folio; no source content was deleted to obtain a pass.

## Limits

Existing same-user verifier forgery remains a documented false acceptance, not a fixed security boundary. This retrieval change does not repair that separate limitation. No email or Gmail draft was changed. No live SharePoint content was overwritten. Later chapters remain separate work.
