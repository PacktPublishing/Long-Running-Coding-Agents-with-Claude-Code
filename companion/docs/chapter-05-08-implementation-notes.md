# Implementation and historical execution notes

## Reader and parser mechanics relocated in v6

Chapter 6's source reader performs its own identifier check for direct callers. It opens the operator-selected root directory, then one relative filename through that directory descriptor. Root and final-component symlinks are refused. A regular-file check rejects directories and special files. Reads stop at `MAX_BYTES + 1`; the operator controls the root ancestry and concurrent modification.

The issue parser permits exactly `id`, `title` and `body`, binds the ID to the request, requires strings and rejects selected control characters and duplicate JSON keys. Raw input is bounded at 8,192 bytes, title at 160 characters and body at 4,000 characters. Redacted canonical JSON uses sorted keys and ASCII escaping and is checked against the byte limit again because serialisation can expand it.

Chapter 8's hook parser rejects missing fields, duplicate JSON keys, invalid UTF-8 and events above 32 KiB. Malformed input or an essential gate exception emits `continue: false` and a fixed stop reason. A recognized Stop event exits 0 so that it halts; other events and unparseable input exit 2. Admitted fake operations emit an empty permission decision so they do not pre-approve a real tool. `essential_process` uses a fixed argument vector without a shell and requires an exact positive JSON decision. Missing executable, nonzero exit, malformed response and timeout tests retain zero fake-target calls. Failure before the adapter can emit output still needs an independently controlled deployment supervisor. The trusted `record_receipt` reader requests at most 65,537 bytes and rejects input above 65,536 bytes before decoding. The Chapter 8-9 regression tests check the requested read bound and invalidation of earlier passing evidence on oversized replacement. This bounds ordinary-file input; it does not authenticate the writer, prevent FIFO waits or close hostile filesystem races.

These details were moved from reader prose. Counts below are historical, not current release claims.

Spill publication never truncates an existing destination inode. It exclusively creates a new temporary file in the spill directory, writes the source bytes, closes it, then atomically replaces the digest-named directory entry. Existing correct or corrupt spills are replaced, not modified in place. A regression pre-creates that entry as a hard link to an outside sentinel and confirms the sentinel remains byte-identical. Temporary files are removed if publication fails. This is atomic visibility, not a crash-durability guarantee: the writer does not `fsync` the file or directory. Source and reader roots are normalised before checking their descendants; root ancestry is not universally rejected. Roots and their ancestors must remain operator-controlled and stable throughout the run. Concurrent directory replacement can race the symlink precheck.

The refreshed scoped run reports 30 passing retrieval tests and 97.73% statement coverage for `patchpilot.retrieval` (129 of 132 statements). The full companion suite also passes under optimised Python. The earlier two demo executions under Python 3.11.15 returned `ready` with identical recorded stdout.

The scoped run produced `46 passed`. The demo exited successfully and checked that the fixture bytes were unchanged. Its ordered statuses were:

The refreshed scoped run passed 47 tests covering the chapter fixtures, CLI exit semantics and package assertions. Parent-process statement coverage was 58.62% for `diagnose.py` and 76.92% for `verify.py`; child-process execution is not included in those measurements. The tests also check that both `SKILL.md` files retain manual invocation and contain no tool grants or fork setting.
