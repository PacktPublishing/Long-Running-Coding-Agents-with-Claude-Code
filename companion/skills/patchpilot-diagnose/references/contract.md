# Diagnosis contract 1.0.0

Input is exactly an object with `schema_version` equal to `1.0.0` and `observed_test_ids`, a list of unique strings drawn from `stable-cursor`, `alpha-page-exact`, `unknown-tenant`. These IDs are caller assertions, not evidence of passing execution.

Output has `schema_version`, `skill`, `status`, `missing_test_ids`, `authority`, `accepted`, and `reference_sha256`. Status is `needs-evidence` when any required ID is absent, otherwise `ready-for-verification`. Authority is always `advisory` and accepted always false. No missing IDs means only that the supplied list is complete.

The deterministic `select(intents)` helper accepts a list of string tags. It returns `selected`, `none`, or `ambiguous` plus `skill` (`diagnose`, `verify`, or null). It does not read SKILL.md or classify natural language. Triggers are a separate test surface from execution.

The CLI reads one operator-selected JSON path, writes only stdout and returns 0 for a valid advisory result or 2 for blocked input/reference. It does not choose input paths from reference material. Known fixed reference bytes are checked before diagnosis. This is accidental-change detection, not protection against an attacker who can edit the script too.

Rollback: remove a deliberately installed copy or restore a reviewed package version, then rerun its fixtures. Do not roll back evidence by deleting failed results. Original synthetic teaching content; no third-party code copied.
