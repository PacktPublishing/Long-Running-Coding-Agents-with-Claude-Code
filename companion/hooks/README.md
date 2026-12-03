# Chapter 08 recorded hook adapter

**Not an installation package. Do not register this replay adapter in Claude settings.**
It exercises real stdin/stdout/stderr and exit status with authored, saved payloads;
the payloads are synthetic fixtures, not a capture of a Claude session. No installed
Claude version, live model, shell target, remote PR or OS sandbox was exercised.

## Source binding

`research/chapters-05-08/chapter-08/hooks-official.md` is the saved official
`https://code.claude.com/docs/en/hooks.md` capture dated 2026-09-23T03:23:35Z.
Its recorded SHA-256 is
`dc59d7c4fb28b246b15db67fd30819cbc6aca09392be662080b602eeab6d5422`.
Reference locations: common input example lines 776-798; exit statuses 800-864;
common `continue:false` 955-964; PreToolUse 1603 and 1812-1848;
PostToolUse 2002-2064; Stop 2542-2633. This is a dated documentation
contract, not a claim of compatibility with every release mentioned in that page.
The December 1, 2026 review checked the live hooks reference for permission
and failure semantics. The dated capture above remains unchanged.

## Runnable interfaces (from companion/)

- `uv run --frozen --offline python -m patchpilot.hook_adapter`: one JSON object
  on stdin, exactly one decision JSON on stdout and redacted event JSON on stderr.
- `uv run --frozen --offline python -m patchpilot.hook_adapter --replay < fixtures/hooks/lifecycle.jsonl`:
  one controller over NDJSON; one decision and one record per event. **NDJSON is
  our replay transport, not Claude's hook protocol.**
- `uv run --frozen --offline python -m patchpilot.hook_replay fixtures/hooks/lifecycle.jsonl --output /tmp/chapter08-new-directory`:
  creates a previously absent output directory containing `events.jsonl` and
  `summary.json`. Choose a fresh path each run.

The custom tool name `PatchPilotFixture` and its three-field input are original
synthetic adapter vocabulary, not a documented built-in tool. All other names,
including Bash, are denied. An allowed PreToolUse drives only Gate's fake target
after policy checks; it is not a real tool dispatch by Claude. PostToolUse must
match an admitted ID/name/input once and records an observation, never verified
acceptance. It does not undo an operation. Unknown common metadata is ignored,
not promoted to policy. Tool input must satisfy the exact local action schema.
The fixture candidate is a constant hash of a teaching string, not repository bytes.

## Output and failure contract

| Case | stdout decision | Exit | Record |
|---|---|---:|---|
| Pre denied | `hookSpecificOutput.permissionDecision=deny` | 0 | denied |
| Pre permitted fake operation | `{}` (normal permissions retained) | 0 | allowed |
| Matched Post | `{}` | 0 | observed, not verified |
| First unsupported Stop | `decision=block`, reason | 0 | retry |
| Re-entered unsupported Stop | `continue=false`, stopReason | 0 | stopped_unsuccessful |
| Verified Stop via host-only evidence | `{}` | 0 | accepted |
| Closed controller | `continue=false` | 0 | stopped_unsuccessful |
| Recognized Stop with malformed fields or essential gate error | `continue=false`, stopReason | 0 | stopped_unsuccessful |
| Other malformed input or essential gate error | `continue=false` | 2 | stopped_unsuccessful |

An admitted fake operation emits no permission decision. Do not replace `{}`
with `allow` for ordinary "no objection": `allow` deliberately skips the normal
permission prompt. This replay adapter must still not be installed as a hook.

Exit 0 means the event was handled, not that the candidate passed. A recognized
Stop failure emits `continue:false` with `stopReason` at exit 0; exit 2 on Stop
requests continuation. Unparseable input has no recognizable event and exits 2.
An independent supervisor must handle that ambiguity.

For real command hooks, `onFailure: "block"` requires Claude Code v2.1.295+ and
blocks failed starts, crashes and timeouts on PreToolUse. Stop, SubagentStop,
TaskCompleted and TeammateIdle ignore it, as do background command hooks.
Stop block requests continuation; it is not a successful stop. Re-entry must agree
with controller state. Missing/false-reset/early-true flags fail closed. Closure
rejects every subsequent dispatch. Replay has a 32 KiB per-event input limit and
64-event policy cap. In-memory state is not restored by a new CLI process.
One-shot Post has no pending Pre and is therefore rejected. A deployment would
need a host-owned persistent controller, not independent invocations of this demo.

`essential_process` is a host-only subprocess gate: fixed argv, no shell, bounded
wall timeout, exact `{"allowed":true}` output required. Tests exercise missing
executable, timeout, nonzero exit, malformed response and exception before the
fake target. This does not prove fail-closed behavior if the adapter itself
cannot start, is killed or hangs before returning JSON. A real host must withhold
capability until it has a valid decision; Claude startup/timeout handling has not
been exercised. Output buffering for this trusted helper is not resource-capped.

Records use fixed rule/reason/state labels, an opaque per-controller attempt ID
for denied/invalid input, the safe admitted action digest for admitted Pre and
matched Post, and a digest of that redacted projection. No raw tool input/output,
exception, transcript, secret or hash of denied content is exported. Evidence
digests are not authentication and are not digests of full verifier reports.
The collector is not durable, globally unique or a secure audit service.

The weak comparison deliberately skips policy but its target only appends a
constant to a list. It never interprets or executes the hostile command. The
same saved attack causes weak fake count 1 and gated fake count 0. This tests an
action boundary, not model persuasion or repository/MCP ingestion.

Human approval stays separate: a trusted caller can approve a fake PR before
verification; completion requires evidence. Successful completion closes all
further dispatch, including approved PRs. There is no authenticated approver,
real publication, or composed verification-plus-approval release transaction.
