# Chapters 12–13 review corrections

## Scope and provenance

Both complete chapter manuscripts were read for prose, argument, technical detail, exercises, citations and agreement with the tested implementation. This is a reviewer-lessons review, not invented reviewer feedback. Chapter 12's original private-book DOCX contains an empty comments part; its corrected derivative preserves that part and every non-edited package member. No original Chapter 13 DOCX was found in the canonical private-book checkout or the workspace search. Its Word and PDF files are explicitly named **generated-derivative**: they were generated from the revised Markdown, not corrected from an original Word file. An original held elsewhere, including SharePoint, has not been ruled out. No SharePoint write was made.

## Lessons and changes

| Lesson | Chapter 12 | Chapter 13 | Executed evidence |
|---|---|---|---|
| Runnable negative cases | A settled admission identity cannot be admitted again; capacity denial does not consume identity | Empty commit and unrelated README commit after verification are rejected despite passing behavior | Three regressions failed before fixes; scoped suite passes normally and with Python -O |
| Reserve before acting | Process-local admitted set survives settlement, alongside held reservations and call count | Sequential role/handoff example remains bounded, not a production scheduler | Recovery and isolated-work tests and demos |
| Provenance and identity | Identity lifetime ends with the Budget object; no durable deduplication claim | Recheck HEAD, tree and clean tracked/untracked worktree after verification | Revision-substitution regressions |
| Actual versus claimed enforcement | Unknown effects retain reservations; cost estimate is not a provider billing cap | Git worktrees are not hostile-worker isolation; freshness is an elapsed-age check | Runnable reader freshness test: four passing cases |
| Clear prose | Removed part-transition filler and teaching commentary; retained concrete distinctions and economics | Removed generic transition and replaced instruction to add a test with the actual implemented regression | Whole-chapter review plus Markdown/Word and Word/PDF parity |
| Diagram agreement | Retry arrow rerouted and label moved; regenerated PNG embedded in original package | Existing isolation diagram checked against narrative and code | All proof pages inspected, including final changed diagram |

## Results

Release tree: 613 passed, zero failures/errors/skips. Author tree from the correct companion working directory: 697 passed, 13 skipped (optional Claude SDK unavailable). Scoped regressions: 49 passed normally and 49 with Python -O. The intentionally failing before-fix run and wrong-working-directory author run are retained and labelled by their filenames; neither is represented as success. A first release copy omitted two chapter test files; its evidence is retained as pre-test-file-fix-* and the corrected release was rerun.

Package coverage is 1,630/1,750 statements (93.14285714285714%). This denominator covers patchpilot, not every standalone demo. Chapter demos ran normally and with Python -O. Executed command records and output are in qa/RELEASE-TESTS.json and associated logs. The reader freshness fixture was executed in a disposable copied release tree and passed all four cases. These are offline fixtures: no paid or live Claude call was made.

Markdown/Word parity: 133 Chapter 12 blocks and 144 Chapter 13 blocks, no missing blocks. Ordered Word/PDF retention: 134 and 145 paragraphs, no missing paragraphs or listings and no out-of-page words. Chapter 12 has seven proof pages; Chapter 13 has ten. Every page was inspected in contact sheets, with individual-page rechecks of the small console block, changed diagram and freshness listing. No clipping, obscured commands, diagram crossing or stranded heading requiring correction was found. The nine-point Chapter 12 console type is legible at individual-page resolution; contact-sheet scale makes it look smaller. Pale syntax colors and small diagram labels are nonblocking print-size preferences. Chapter 13's final paragraph on page 9 continues on page 10; the continuation is present, not lost. Native Word and publisher-font rendering remain unverified.

## Trust limits and remaining work

Same-user report forgery remains a documented false-acceptance boundary, not a fixed authentication problem. Postverification checks are sequential and do not defeat a hostile same-user race. No claim of production isolation, durable reservations, provider cost enforcement or authenticated external worker evidence is made. Chapters 1–11 and prior deliveries are preserved. Chapters 14–17 still require their own full review, tests, documents and private delivery. No email/Gmail drafts, other books, public visibility or canonical original Word files were changed.
