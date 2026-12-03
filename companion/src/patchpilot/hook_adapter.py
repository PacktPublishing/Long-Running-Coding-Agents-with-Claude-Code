"""Recorded-payload adapter, NOT installed Claude enforcement.

Source: saved hooks-official.md (2026-09-23), common JSON output,
PreToolUse/PostToolUse/Stop sections. Only the synthetic PatchPilotFixture tool
can dispatch, and only to gates.py's inert operations. JSONL replay keeps one
controller alive; separate one-shot processes deliberately do not share state.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import subprocess
import sys
from typing import Callable

from patchpilot.gates import Action, Gate

LIMIT = 32768
CANDIDATE = sha256(b"recorded synthetic candidate").hexdigest()
FIXTURE = "fixtures/readme.txt"


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def parse(text: str) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result
    if len(text.encode("utf-8")) > LIMIT:
        raise ValueError("oversized input")
    data = json.loads(text, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))
    if type(data) is not dict:
        raise ValueError("object required")
    return data


def essential_process(argv: list[str], timeout: float = 0.5) -> None:
    """Trusted-host argv only; never supplied by an event. No shell.

    A failed start, timeout, nonzero exit or wrong response cannot grant access.
    stdout/stderr remain private and are never copied into event records.
    """
    result = subprocess.run(argv, input="", capture_output=True, text=True,
                            timeout=timeout, check=False)
    if result.returncode != 0:
        raise ValueError("essential gate unavailable")
    response = parse(result.stdout)
    if set(response) != {"allowed"} or response["allowed"] is not True:
        raise ValueError("essential gate unavailable")


@dataclass(frozen=True)
class Reply:
    output: dict
    code: int
    record: dict


class Controller:
    """Host-owned finite replay session; nothing here authenticates a verifier."""

    def __init__(self, *, check: Callable[[], None] = lambda: None,
                 gate: Gate | None = None, candidate: str = CANDIDATE):
        self.calls: list[Action] = []
        self.gate = gate if gate is not None else Gate(
            {FIXTURE: "synthetic local fixture"}, ("tenant-boundary",),
            observer=self.calls.append, max_retries=1)
        self.candidate = candidate
        self.check = check
        self.closed = False
        self.retry = False
        self.session: str | None = None
        self.pending: dict[str, tuple[str, str]] = {}
        self.seen: set[str] = set()
        self.sequence = 0

    def reply(self, event: str, rule: str, state: str, output: dict,
              code: int = 0, action: str | None = None) -> Reply:
        # Redact by construction: NO raw input, response, session, path, message,
        # exception text, or raw-content hash. Digest covers this public projection.
        record = {"event": event, "rule": rule, "reason": rule,
                  "state": state, "action_identity": action or f"attempt:{self.sequence:04d}"}
        record["evidence_digest"] = sha256(canonical(record).encode()).hexdigest()
        return Reply(output, code, record)

    def terminal(self, event: str, rule: str, code: int = 0) -> Reply:
        # Exit 2 on Stop requests continuation; halt with JSON at exit 0.
        if event == "Stop":
            code = 0
        self.closed = True
        self.pending.clear()
        return self.reply(event, rule, "stopped_unsuccessful",
                          {"continue": False, "stopReason": rule}, code)

    def handle(self, text: str) -> Reply:
        self.sequence += 1
        if self.sequence > 64:
            return self.terminal("invalid", "controller.event_cap", 2)
        event = "invalid"
        try:
            data = parse(text)
            name = data.get("hook_event_name")
            if type(name) is not str or name not in ("PreToolUse", "PostToolUse", "Stop"):
                raise ValueError("unsupported event")
            event = name
            for key in ("session_id", "transcript_path", "cwd", "permission_mode"):
                if type(data.get(key)) is not str or not data[key]:
                    raise ValueError("missing common field")
            if self.closed:
                return self.terminal(event, "controller.closed")
            if self.session is None:
                self.session = data["session_id"]
            if self.session != data["session_id"]:
                raise ValueError("session changed")
            self.check()  # Essential trusted-host gate runs before any fake dispatch.
            if event == "Stop":
                if type(data.get("stop_hook_active")) is not bool:
                    raise ValueError("missing reentry flag")
                if data["stop_hook_active"] != self.retry:
                    return self.terminal(event, "stop.reentry_mismatch")
                if self.pending:
                    return self.terminal(event, "stop.pending_tool")
                decision = self.gate.complete(self.candidate)
                if decision.allowed:
                    self.closed = True
                    return self.reply(event, "stop.accepted", "accepted", {})
                if self.retry:
                    return self.terminal(event, "stop.exhausted")
                self.retry = True
                return self.reply(event, "stop.evidence_missing", "retry",
                                  {"decision": "block", "reason": "Fresh trusted verification required"})
            if (type(data.get("tool_name")) is not str
                    or type(data.get("tool_input")) is not dict
                    or type(data.get("tool_use_id")) is not str or not data["tool_use_id"]):
                raise ValueError("invalid tool envelope")
            ident = data["tool_use_id"]
            binding = canonical([data["tool_name"], data["tool_input"]])
            if event == "PostToolUse":
                pending = self.pending.pop(ident, None)
                if "tool_response" not in data or pending is None or pending[0] != binding:
                    raise ValueError("unmatched post event")
                # Successful-tool observation is NOT an acceptance receipt. Even
                # tool_response={tests:[...pass...]} never calls record_receipt.
                return self.reply(event, "post.observed_untrusted", "observed", {}, action=pending[1])
            if ident in self.seen:
                raise ValueError("duplicate pre event")
            self.seen.add(ident)
            allowed = False
            action_id = None
            rule = "pre.capability_denied"
            if data["tool_name"] == "PatchPilotFixture":
                try:
                    action = Action.parse(data["tool_input"])
                except (TypeError, ValueError):
                    action = None
                if action is not None and action.candidate_digest == self.candidate:
                    # This is the ONLY target: Gate's fake operations. Not Claude's
                    # real tool execution. Policy runs before its observer spy.
                    decision = self.gate.dispatch(data["tool_input"])
                    allowed = decision.allowed
                    action_id = action.digest if allowed else None
                    rule = "pre.fake_allowed" if allowed else "pre.policy_denied"
            if allowed and action_id is not None:
                self.pending[ident] = (binding, action_id)
            # No objection is not pre-approval of a real tool. Preserve its
            # normal permission flow; only the inert target ran above.
            output = {} if allowed else {"hookSpecificOutput": {
                "hookEventName": event, "permissionDecision": "deny",
                "permissionDecisionReason": rule}}
            return self.reply(event, rule, "allowed" if allowed else "denied",
                              output, action=action_id)
        except Exception:
            # Never echo exception details, which can contain synthetic secrets.
            # Generic continue:false terminates instead of requesting Stop recursion.
            return self.terminal(event, "adapter.invalid_or_unavailable", 2)


def main() -> int:
    controller = Controller()
    replay = sys.argv[1:] == ["--replay"]
    if sys.argv[1:] and not replay:
        reply = controller.terminal("invalid", "adapter.arguments", 2)
        print(canonical(reply.output))
        print(canonical(reply.record), file=sys.stderr)
        return reply.code
    code = 0
    if replay:
        # NDJSON is a local replay transport, NOT the product's hook protocol.
        while True:
            text = sys.stdin.buffer.readline(LIMIT + 1)
            if not text:
                break
            try:
                reply = controller.handle(text.decode("utf-8"))
            except UnicodeError:
                reply = controller.terminal("invalid", "adapter.invalid_or_unavailable", 2)
            print(canonical(reply.output))
            print(canonical(reply.record), file=sys.stderr)
            code = max(code, reply.code)
            if len(text) > LIMIT or controller.sequence > 64:
                break
        if controller.sequence == 0:
            reply = controller.terminal("invalid", "adapter.empty_replay", 2)
            print(canonical(reply.output))
            print(canonical(reply.record), file=sys.stderr)
            code = 2
    else:
        try:
            reply = controller.handle(sys.stdin.buffer.read(LIMIT + 1).decode("utf-8"))
        except UnicodeError:
            reply = controller.terminal("invalid", "adapter.invalid_or_unavailable", 2)
        print(canonical(reply.output))
        print(canonical(reply.record), file=sys.stderr)
        code = reply.code
    return code


if __name__ == "__main__":
    raise SystemExit(main())
