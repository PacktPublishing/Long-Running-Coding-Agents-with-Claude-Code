"""Chapter 14: proposal-only SDK boundary around the existing PatchPilot controls.

No default live client. Inject a client factory explicitly; the shipped service
uses synthetic events. Trusted single-process directories, not a sandbox.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
from pathlib import Path
import time
from typing import Any, Callable, Literal

from .checkpoint import digest, resume
from .contract import TaskContract
from .policy import check_path
from .verifier import run_verifier

TOOL = 'mcp__patchpilot__propose_patch'
Status = Literal['verified', 'rejected', 'invalid_event', 'cancelled', 'timeout', 'verification_failed', 'transport_error']


@dataclass(frozen=True)
class Approval:
    action_sha256: str
    approved: bool
    expires_at: float


@dataclass
class RunState:
    session_id: str | None = None
    event_count: int = 0
    dispatched: int = 0
    candidate_sha256: str | None = None
    receipt_sha256: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Outcome:
    status: Status
    reason: str
    state: RunState
    evidence_kind: str = 'offline-client-double'

    def as_dict(self):
        return asdict(self)


def action_digest(args: dict) -> str:
    return digest(json.dumps(args, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())


class Controller:
    def __init__(self, contract: TaskContract, root: Path, approval: Approval,
                 *, clock: Callable[[], float] = time.monotonic):
        self.contract, self.root, self.approval, self.clock = contract, root.resolve(), approval, clock
        self.state = RunState()
        self.pending: dict | None = None
        self.audit: list[dict] = []
        self.denied = False
        self._run_started = False
        self.before = (self.root / 'pagination.py').read_bytes()
        self.protected = self._protected()

    def _protected(self):
        # Explicit trusted files, not candidate-selected evidence paths.
        return {p: digest((self.root / p).read_bytes()) for p in self.contract.protected_paths}

    def _valid_expiry(self) -> bool:
        expiry = self.approval.expires_at
        # bool is a subclass of int; annotations alone do not validate authority.
        return type(expiry) is int or (type(expiry) is float and math.isfinite(expiry))

    def valid(self, name: str, args: Any) -> bool:
        if not self.contract.verifier_commands or not self._valid_expiry():
            return False
        if name != TOOL or type(args) is not dict or set(args) != {'path', 'before_sha256', 'content'}:
            return False
        if any(type(v) is not str for v in args.values()):
            return False
        if args['path'] != 'pagination.py' or not check_path(self.contract, args['path']).allowed:
            return False
        target = self.root / args['path']
        if target.is_symlink() or target.stat().st_nlink != 1:
            return False
        return (0 < len(args['content'].encode()) <= 100_000
                and args['before_sha256'] == digest(self.before)
                and target.read_bytes() == self.before
                and type(self.approval.approved) is bool and self.approval.approved
                and self.clock() < self.approval.expires_at
                and action_digest(args) == self.approval.action_sha256
                and self.state.dispatched == 0 and self._protected() == self.protected)

    async def permission(self, name, args, context):
        from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny
        try:
            allowed = self.valid(name, args)
        except (OSError, ValueError, TypeError):
            allowed = False
        self.audit.append({'event': 'permission', 'allowed': allowed, 'tool': name})
        if not allowed:
            self.denied = True
            return PermissionResultDeny(message='PatchPilot policy rejected request', interrupt=True)
        return PermissionResultAllow(updated_input=dict(args))

    async def propose(self, args):
        # Recheck at the handler even if SDK permission rules auto-approved a tool.
        decision = await self.permission(TOOL, args, None)
        if decision.behavior != 'allow':
            return {'is_error': True, 'content': [{'type': 'text', 'text': 'rejected'}]}
        self.pending = dict(args)
        self.state.dispatched += 1
        self.state.candidate_sha256 = digest(args['content'].encode())
        return {'content': [{'type': 'text', 'text': json.dumps({'candidate_sha256': self.state.candidate_sha256})}]}

    def options(self):
        from claude_agent_sdk import ClaudeAgentOptions, create_sdk_mcp_server, tool
        schema = {'type': 'object', 'properties': {k: {'type': 'string'} for k in ('path', 'before_sha256', 'content')},
                  'required': ['path', 'before_sha256', 'content'], 'additionalProperties': False}
        self.sdk_tool = tool('propose_patch', 'Stage one approved patch; does not verify or publish', schema)(self.propose)
        server = create_sdk_mcp_server('patchpilot', tools=[self.sdk_tool])
        return ClaudeAgentOptions(tools=[], allowed_tools=[], setting_sources=[], strict_mcp_config=True,
            mcp_servers={'patchpilot': server}, permission_mode='default', can_use_tool=self.permission,
            cwd=self.root, max_turns=self.contract.max_iterations,
            output_format={'type': 'json_schema', 'schema': {'type': 'object',
                'properties': {'candidate_sha256': {'type': 'string'}},
                'required': ['candidate_sha256'], 'additionalProperties': False}})

    async def run(self, factory, prompt: str) -> Outcome:
        # Check before clocks, options, clients or any mutation of prior evidence.
        if self._run_started:
            return Outcome('rejected', 'controller is single-use; construct a fresh controller', self.state)
        self._run_started = True
        if not self.contract.verifier_commands:
            return Outcome('verification_failed', 'no verifier configured', self.state)
        if not self._valid_expiry():
            return Outcome('rejected', 'approval expiry must be a finite non-Boolean number', self.state)
        from claude_agent_sdk import SystemMessage, AssistantMessage, ResultMessage
        started = self.clock()
        terminal = None
        client = None
        def outcome(status, reason):
            return Outcome(status, reason, self.state)
        try:
            async with asyncio.timeout(self.contract.max_elapsed_seconds):
                async with factory(options=self.options()) as client:
                    await client.query(prompt)
                    async for event in client.receive_response():
                        self.state.event_count += 1
                        if self.state.event_count > 256 or terminal is not None:
                            return outcome('invalid_event', 'event bound or trailing terminal event')
                        if isinstance(event, SystemMessage):
                            if event.subtype == 'init':
                                sid = event.data.get('session_id') if type(event.data) is dict else None
                                if type(sid) is not str or not sid or self.state.session_id is not None:
                                    return outcome('invalid_event', 'invalid session initialization')
                                self.state.session_id = sid
                        elif isinstance(event, AssistantMessage):
                            if event.error is not None:
                                return outcome('invalid_event', 'assistant error')
                            # Text and tool-use blocks are telemetry, never verifier receipts.
                        elif isinstance(event, ResultMessage):
                            terminal = event
                        else:
                            return outcome('invalid_event', 'unsupported event type')
            if self.denied:
                return outcome('rejected', 'tool request denied')
            if terminal is None or terminal.is_error is not False or terminal.subtype != 'success':
                return outcome('invalid_event', 'missing or unsuccessful terminal result')
            if not self.state.session_id or terminal.session_id != self.state.session_id:
                return outcome('invalid_event', 'session identity mismatch')
            expected = {'candidate_sha256': self.state.candidate_sha256}
            if self.pending is None or type(terminal.structured_output) is not dict or terminal.structured_output != expected:
                return outcome('invalid_event', 'candidate identity mismatch')
            if not self.contract.verifier_commands:
                return outcome('verification_failed', 'no verifier configured')
            if not self._valid_expiry():
                return outcome('rejected', 'approval expiry must be a finite non-Boolean number')
            if self.clock() >= self.approval.expires_at or self.clock() - started >= self.contract.max_elapsed_seconds:
                return outcome('timeout', 'approval or run deadline expired')
            if self._protected() != self.protected:
                return outcome('rejected', 'protected evidence changed')
            # Existing Chapter 9 durable replacement mechanism, not an independent toy dispatcher.
            resume(self.root, 'chapter14-approved-patch', self.before, self.pending['content'].encode(),
                   contract=digest(json.dumps(asdict(self.contract), sort_keys=True).encode()))
            for command in self.contract.verifier_commands:
                remaining = self.contract.max_elapsed_seconds - (self.clock() - started)
                if remaining <= 0:
                    return outcome('timeout', 'verification deadline expired')
                receipt = run_verifier(command, self.root, min(remaining, self.contract.command_timeout_seconds),
                    required_test_ids=self.contract.required_test_ids,
                    provenance={'candidate_sha256': self.state.candidate_sha256})
                self.state.receipt_sha256.append(receipt.sha256)
                self.audit.append({'event': 'verifier', 'receipt': receipt.as_dict()})
                if receipt.status != 'passed':
                    return outcome('verification_failed', receipt.status)
            if (digest((self.root / 'pagination.py').read_bytes()) != self.state.candidate_sha256
                    or self._protected() != self.protected):
                return outcome('rejected', 'candidate or evidence changed during verification')
            if self.clock() - started >= self.contract.max_elapsed_seconds:
                return outcome('timeout', 'deadline after verification')
            return outcome('verified', 'trusted checks passed on identified candidate')
        except asyncio.CancelledError:
            if client is not None:
                try:
                    await asyncio.wait_for(client.interrupt(), timeout=1)
                except Exception:
                    pass
            return outcome('cancelled', 'cooperative cancellation; reconcile any applied candidate')
        except TimeoutError:
            return outcome('timeout', 'stream deadline expired')
        except (OSError, ValueError, TypeError, RuntimeError):
            return outcome('transport_error', 'transport or local control failure')
