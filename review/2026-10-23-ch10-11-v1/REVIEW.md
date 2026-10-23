# Chapters 10–11 review corrections

## Scope and reviewer lessons

Both complete chapters were read and reviewed for prose, technical depth, evidence and implementation alignment. Supplied Word files contain zero comments; this is a reviewer-lessons review, not a claim to resolve invented comments. Original packages, earlier deliveries and Chapters 1–9 are preserved. Chapters 12–17 remain outstanding.

Chapter 10 now includes a runnable matching-digest report-forgery regression. A genuine unfiltered result is rejected. Keeping its digest but replacing the tests and acceptance fields produces false acceptance. The passing regression exposes the unauthenticated producer boundary; it is not a forgery defense.

Chapter 11 had a concrete validation defect: ordinary Python equality accepted integer aliases for booleans and float aliases for integer cost. Six negative cases failed before the fix. Recursive structure/type/value comparison now rejects them on baseline and candidate records. A genuine JSON-round-trip regression still passes. This validates local evidence, not remote producer authentication. Evaluation recommendation remains separate from promotion authority.

The full prose review removed generic part-level transitions and teaching commentary, expanded the tested boundary explanation, and preserved citations, exercises, caveats, technical structure and all listings. No keyword-only review or blanket compression.

## Executed evidence

Release: 564 passed. Author tree: 698 passed, 13 skipped (optional Claude SDK absent). Package coverage: 1,632/1,750 statements, 93.25714285714285%; standalone demos are exercised but excluded from that package denominator. Both demos and all executable reader blocks exited zero. Chapter 10 scoped command ran 29 cases; Chapter 11 scoped command ran 14. Logs and exact command records are in qa/.

Full Markdown/Word parity: 146 Chapter 10 blocks and 145 Chapter 11 blocks. Eight listings match exactly. Word/PDF ordered paragraph retention: no missing paragraphs or out-of-page words. All 17 pages reviewed in five contact sheets (Chapter 10: nine; Chapter 11: eight). No clipping, obscured commands, stranded headings or split JSON found. Chapter 10's large diagram starts on the next page, leaving lower whitespace on page 3; its evidence table spans pages 7–8 with repeated column headings and intact rows. These remain nonblocking layout limitations. Short closing pages and small code labels remain cosmetic limitations. Native Word/publisher-font rendering is unverified.

## Limits

These are offline local fixtures, not live Claude integrations, authenticated external workers or production isolation. No paid calls, email changes, SharePoint overwrite or visibility changes. Existing source footers retain the baseline draft version/date; filenames and this review identify the corrected delivery.
