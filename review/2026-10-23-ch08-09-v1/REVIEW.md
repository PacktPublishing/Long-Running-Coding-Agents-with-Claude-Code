# Chapters 8–9 review corrections

## Scope and reviewer lessons

Both complete chapters received the prose and implementation review. The supplied originals contain no reviewer comments; these are reviewer-lesson corrections, not invented comment resolutions. Original package parts remain unchanged except the body, footer, and explicitly hashed Chapter 9 recovery figure. Accepted Chapters 1–7 and prior versions are preserved. Chapters 10–17 remain outstanding.

- Chapter 8: receipt input is bounded before decoding/parsing (65,537 requested bytes; 65,536 accepted maximum). Oversized/invalid replacement invalidates earlier passing evidence. Negative tests exercise the read request and stale evidence. This does not authenticate a same-user report writer, prevent FIFO blocking, or eliminate hostile filesystem races.
- Chapter 9: exact immutable bytes and allowed crash strings are validated before lock/ledger creation. Negative tests require an unchanged target and no created filesystem entries. Caller validation is not payload authentication.
- Recovery diagram: done/matching returns already_done; done/divergent blocks. Intent compares after first, including equal before/after, then before. Reconciliation fsyncs without replacement; writing replaces and fsyncs. Both record done only after success; fsync failure raises and retains intent.
- Full prose read preserved technical qualifications, citations, exercises and chapter structure. Removed generic transitions and recast an abstract ordering claim as an executable test requirement. Named implementation details replace unsupported assurances. No keyword-only review or wholesale compression.

## Executed checks

Release: 521 passed. Author tree: 690 passed, 13 skipped. Scoped regressions: 148 passed. Release coverage: 1,632/1,750 statements, 93.25714285714285%. Reader commands and Chapter 8/9 demos exited zero; the /tmp replay path alone was redirected to a fresh SSD directory. See exact command records and logs in qa/.

Markdown-to-Word parity: all 187 Chapter 8 and 137 Chapter 9 blocks present; all five and three listings exact. PDF inspection: 10 and 8 pages, no missing/out-of-page words. All final pages inspected through contact sheets. Schema and JSON remain intact; command backgrounds are readable. Chapter 8 body line spacing is 1.10 rather than 1.15; Sources now stays on the final content page, with no sparse trailing page. Native Microsoft Word/publisher-font rendering and live Claude integration remain unverified. No paid calls, email changes, SharePoint overwrite, or visibility changes.

## Limits

Same-user receipt forgery can still be accepted; this remains an explicit trust limitation, not an enforced boundary. Host-enforced recovery is not an exactly-once protocol for external effects. No claims of production isolation, durable distributed reconciliation, or live Claude integration were added.
