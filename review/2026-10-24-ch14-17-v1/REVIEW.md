# Chapters 14–17: final review and delivery evidence

## Scope and provenance

The complete four manuscripts were reviewed, including their examples, exercises, diagrams, references and technical qualifications. The prose pass removed generic transitions and commentary, identified the responsible component, and retained the substantive explanations and negative cases. PROSE-EDITS.json records the precise changes; PROSE-REVIEW-INVENTORY.json identifies the complete chapter bytes and section headings reviewed. No later reviewer comments were supplied: the matrix below applies established reviewer lessons without inventing comments or replies.

All four Word/PDF pairs are **generated derivatives from revised Markdown**, not corrected original Word documents. SOURCE-INVENTORY.json records the canonical private-book checkout searched. No original Chapter 14–17 DOCX was found there; SharePoint availability remains unverified. These files do not inherit original comment anchors or reply threads. No original or earlier delivery was overwritten.

## Lesson matrix

| Lesson | Application | Executed evidence |
|---|---|---|
| Concrete negative examples | Chapter 14 rejects misleading successful output, denied approval and a bad candidate; Chapter 15 exposes policy-canary mismatch; Chapter 16 retains failed applied work without replay; Chapter 17 rejects invalid governance packs | Reader tests extracted from the manuscripts, SDK and graph fault commands, operational tests and governance negative tests |
| Reserve resources before acting | Chapter 15 explains that the persisted admission row is a reservation, not evidence that a process started; reconciliation precedes capacity release | Operational admission and correction tests |
| Bind permission to identity | Chapter 14 separates structured SDK outcomes from action-bound approval and protected verification | SDK controller tests and reader fixture |
| State provenance and trust limits | Chapter 15 explicitly documents the earlier same-user report-forgery false acceptance; consistent local records are not authenticated evidence | Earlier retained probe evidence, local consistency tests; no claim that forgery is fixed |
| Distinguish implemented and proposed paths | Chapter 16 graph remains separate from the service; Chapter 17 labels service-to-graph integration as proposed and governance validation as structural | Graph exercises, architecture diagram and governance tests |
| Give reproducible commands | Optional SDK version is pinned in the reader environment instructions; skipped tests are not presented as enforcement | Author and actual release checkout runs with claude-agent-sdk==0.2.163 |
| Make diagrams and prose agree | Chapter 14 denial box says “No accepted dispatch”, not the overbroad “No proposal dispatch” | Final rasterized diagram and complete proof inspection |
| Remove formulaic prose without removing depth | Named controller responsibility, direct operating instructions, explicit failure checks and retained economic/organizational qualifications | Whole-chapter reading, exact edit ledger and Markdown/Word/PDF retention checks |

## Executed results

- Author checkout: **779 passed**, zero failures/errors/skips.
- Final release checkout: **726 passed**, zero failures/errors/skips. The final test runner's inherited XML filename is `release-final/author-full.xml`; its command record correctly identifies the release working directory. It is not the author result.
- Scoped SDK/service/graph tests: **98 passed normally and 98 passed under Python -O**, on both author and final release trees.
- Final release coverage run: **726 passed**, 2,184 of 2,401 patchpilot statements covered (**90.96%** rounded). This is package statement coverage, not every standalone example or live integration.
- All 18 final-release command records matched their expected exits. SDK denial/bad-candidate and graph denial/bad-candidate deliberately return 3; they are successful negative checks, not successful repairs.
- Manuscript reader fixtures and shell exercises ran against the final release checkout. SDK-shaped events are synthetic. No live or paid Claude calls were made.
- The earlier top-level `release-full.xml` records the pre-sync 613-test release tree. It is retained as historical evidence and is superseded by `release-final/` for this delivery. `attempt1/` preserves the first failed test attempt.

## Document and layout QA

Markdown-to-Word retention checked 135, 125, 119 and 86 blocks for Chapters 14–17 respectively, with none missing. Ordered Word-to-PDF retention checked 136, 126, 120 and 87 paragraphs. No missing listings, paragraphs or out-of-page words were found. All four embedded diagram images were verified. Final PDFs contain 10, 9, 9 and 8 pages; every page was visually inspected in the twelve labeled proof sheets. No blocking clipping, overlap, broken diagram or stranded-heading defect was found. Normal paragraph continuation across pages remains. Code runs use dark Courier New; syntax highlighting does not make them pale.

An attempted render-only suppression of image alt text broke source-to-Word parity; it was reverted rather than weakening the parity check. Final build and document QA passed after that correction. Native Word/publisher-font rendering has not been tested. PDF proof inspection is not a claim of native Word verification.

## Delivery boundaries

Chapters 12–13 were already delivered and their exact immutable remote bytes were re-read for this batch: 50 book files and 39 companion files. PRIOR-REMOTE-BYTE-AUDIT.json records those matches. Earlier chapter packages remain unchanged. This batch adds a separate book delivery directory, a separate companion review directory and the relevant Chapter 14–17 runtime/tests/examples. It does not copy unrelated author-only tests, appendix material or unrelated edits.

Same-user report forgery remains a documented false-acceptance boundary. The local service does not supply hostile-process isolation, durable graph restart, authenticated external approvals or protected production evidence storage. Human ownership records do not establish actual role acceptance. No email/Gmail draft, SharePoint file, other book, public visibility or original Word package was changed. The local audit-only no-ai-slop-changes.json is excluded from both repositories.
