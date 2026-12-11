"""Chapter 16: explicit local repair control using PatchPilot's real boundaries.

Trusted single-owner process; no model transport, persistence or hostile sandbox.
Approval is supplied by the trusted caller, never by a graph event or model text.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
import json
import math
from pathlib import Path
import time
import uuid

from .checkpoint import digest, resume
from .sdk_controller import Controller, TOOL, action_digest
from .verifier import VerificationReceipt, run_verifier

EDGES = {
    'diagnosis': {'approval', 'recovery'},
    'approval': {'implementation', 'recovery'},
    'implementation': {'verification', 'recovery'},
    'verification': {'terminal', 'recovery'},
    'recovery': {'terminal'},
    'terminal': set(),
}


class TransitionError(ValueError):
    pass


class RepairGraph:
    def __init__(self, controller: Controller, proposal: dict, *, seconds=30,
                 clock=time.monotonic):
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError('finite positive graph deadline required')
        if controller.state.dispatched or controller.pending or controller._run_started:
            raise ValueError('fresh controller required')
        # Claim the inherited controller against concurrent/sequential run() reuse.
        controller._run_started = True
        self.controller = controller
        self.contract_sha256 = digest(json.dumps(asdict(controller.contract), sort_keys=True).encode())
        self.proposal = dict(proposal)
        self.clock = clock
        self.deadline = clock() + seconds
        self.run_id = uuid.uuid4().hex
        self.node = 'diagnosis'
        self.status = None
        self.reason = ''
        self.events = []
        self.diagnosis_receipts = []
        self._diagnosis_binding = None
        self.verification_receipts = []
        self.approved_action = None
        self.applied = False
        self._event('enter', 'diagnosis', 'new graph')

    def _event(self, kind, target, reason):
        event = {'sequence': len(self.events), 'run_id': self.run_id,
                 'kind': kind, 'source': self.node, 'target': target,
                 'reason': reason, 'candidate_sha256': self.controller.state.candidate_sha256,
                 'receipts': [r.sha256 for r in self.verification_receipts],
                 'previous': self.events[-1]['sha256'] if self.events else None}
        event['sha256'] = digest(json.dumps(event, sort_keys=True).encode())
        self.events.append(event)

    def _move(self, target, reason):
        if target not in EDGES[self.node]:
            raise TransitionError(f'{self.node} -> {target} is not an edge')
        self._event('transition', target, reason)
        self.node = target

    def _fresh(self, *, after=False):
        c = self.controller
        expected = self.proposal['content'].encode() if after else c.before
        target = c.root / 'pagination.py'
        return (digest(json.dumps(asdict(c.contract), sort_keys=True).encode()) == self.contract_sha256
                and not target.is_symlink() and target.stat().st_nlink == 1
                and target.read_bytes() == expected and c._protected() == c.protected)

    def _checks(self, candidate):
        c = self.controller
        receipts = []
        for command in c.contract.verifier_commands:
            remaining = self.deadline - self.clock()
            if remaining <= 0:
                raise TimeoutError('graph deadline')
            receipts.append(run_verifier(command, c.root,
                min(remaining, c.contract.command_timeout_seconds),
                required_test_ids=c.contract.required_test_ids,
                provenance={'candidate_sha256': candidate, 'graph_run_id': self.run_id}))
        return receipts

    def _diagnosis_identity(self):
        """Bind complete local receipts, not a caller-editable completion Boolean."""
        receipts = self.diagnosis_receipts
        c = self.controller
        candidate = digest(c.before)
        if (not isinstance(receipts, list) or not receipts
                or len(receipts) != len(c.contract.verifier_commands)
                or any(type(r) is not VerificationReceipt for r in receipts)):
            return None
        if any(r.provenance != {'candidate_sha256': candidate, 'graph_run_id': self.run_id}
               or r.cwd != str(c.root.resolve())
               or r.status not in ('passed', 'process_failed')
               or (r.status == 'process_failed' and r.exit_code != 1)
               for r in receipts):
            return None
        if all(r.status == 'passed' for r in receipts):
            return None
        # Snapshot serialized content: frozen receipts still contain mutable dicts.
        return (self.run_id, candidate, tuple(
            digest(json.dumps(r.as_dict(), sort_keys=True, separators=(',', ':')).encode())
            for r in receipts))

    def _fail(self, reason):
        self.reason = reason
        self._move('recovery', reason)

    async def step(self, expected=None):
        """Execute only the current node. expected is a caller CAS, not routing input."""
        if expected is not None and expected != self.node:
            self._event('refused', self.node, 'caller expected wrong node')
            raise TransitionError('unexpected current node')
        if self.node == 'terminal':
            raise TransitionError('terminal graph cannot execute again')
        c = self.controller
        try:
            if self.node != 'recovery' and self.clock() >= self.deadline:
                raise TimeoutError('graph deadline')
            if self.node == 'diagnosis':
                if not c.contract.verifier_commands or not c.valid(TOOL, self.proposal):
                    self._fail('preflight or authority rejected')
                else:
                    self.diagnosis_receipts = self._checks(digest(c.before))
                    if not self._fresh():
                        self._fail('stale diagnosis evidence')
                    elif any(r.status not in ('passed', 'process_failed') or
                             (r.status == 'process_failed' and r.exit_code != 1)
                             for r in self.diagnosis_receipts):
                        self._fail('diagnosis infrastructure failure or timeout')
                    elif all(r.status == 'passed' for r in self.diagnosis_receipts):
                        self._fail('baseline already passes; repair not justified')
                    else:
                        self._diagnosis_binding = self._diagnosis_identity()
                        self._move('approval', 'baseline checks did not pass; review exact proposal')
            elif self.node == 'approval':
                if (self._diagnosis_binding is None
                        or self._diagnosis_identity() != self._diagnosis_binding):
                    self._fail('diagnosis evidence absent, changed or foreign')
                elif not self._fresh() or not c.valid(TOOL, self.proposal):
                    self._fail('approval absent, expired, mismatched or evidence stale')
                else:
                    self.approved_action = action_digest(self.proposal)
                    self._move('implementation', 'trusted approval binds exact action')
            elif self.node == 'implementation':
                if (self.approved_action != action_digest(self.proposal)
                        or not self._fresh() or not c.valid(TOOL, self.proposal)):
                    self._fail('implementation guard rejected')
                else:
                    staged = await c.propose(self.proposal)
                    if staged.get('is_error') or c.pending is None:
                        self._fail('owned proposal handler rejected')
                    else:
                        resume(c.root, 'chapter16-' + self.run_id, c.before,
                               c.pending['content'].encode(),
                               contract=digest(json.dumps(asdict(c.contract), sort_keys=True).encode()))
                        self.applied = True
                        self._move('verification', 'checkpoint replacement completed')
            elif self.node == 'verification':
                if (not self.applied or not self._fresh(after=True)
                        or self.approved_action != action_digest(self.proposal)
                        or c.state.candidate_sha256 != digest(self.proposal['content'].encode())):
                    self._fail('candidate or protected evidence stale')
                else:
                    self.verification_receipts = self._checks(c.state.candidate_sha256)
                    c.state.receipt_sha256 = [r.sha256 for r in self.verification_receipts]
                    if (len(self.verification_receipts) == len(c.contract.verifier_commands)
                            and all(r.status == 'passed' for r in self.verification_receipts)
                            and self._fresh(after=True) and self.clock() < self.deadline):
                        self.status = 'verified'
                        self._move('terminal', 'all trusted checks passed on current candidate')
                    else:
                        self._fail('verification failed, timed out or evidence changed')
            elif self.node == 'recovery':
                # Reconciliation is read-only: never retry an uncertain replacement.
                current = digest((c.root / 'pagination.py').read_bytes())
                self.status = 'dead_letter' if (self.applied or current != digest(c.before)) else 'rejected'
                self._move('terminal', self.reason + '; retained workspace; no automatic replay')
        except (OSError, ValueError, TypeError, RuntimeError, TimeoutError) as exc:
            if self.node == 'recovery':
                self.status = 'dead_letter'
                self._move('terminal', 'reconciliation failed; manual investigation required')
            else:
                self._fail(type(exc).__name__ + ': ' + str(exc))
        return self.node

    async def run(self):
        while self.node != 'terminal':
            await self.step()
        return self.result()

    def result(self):
        return {'run_id': self.run_id, 'node': self.node, 'status': self.status,
                'reason': self.reason, 'applied': self.applied,
                'candidate_sha256': self.controller.state.candidate_sha256,
                'diagnosis_receipts': [r.as_dict() for r in self.diagnosis_receipts],
                'verification_receipts': [r.as_dict() for r in self.verification_receipts],
                'path': list(self.events), 'evidence_kind': 'offline-local-graph'}


def main(argv=None):
    from .sdk_service import fixture
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--fault', choices=['', 'deny', 'bad-candidate'], default='')
    args = parser.parse_args(argv)
    from .cli import require_external_run_dir
    require_external_run_dir(args.root)
    args.root.mkdir(parents=True, exist_ok=False)
    controller, proposal = fixture(args.root, fault=args.fault)
    graph = RepairGraph(controller, proposal)
    result = asyncio.run(graph.run())
    (args.root / 'graph.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'applied': result['applied'],
                      'path': [e['target'] for e in result['path']]}))
    return 0 if result['status'] == 'verified' else 3


if __name__ == '__main__':
    raise SystemExit(main())
