"""Offline recovery policy. Trusted fixtures; accounting is process-local."""
from dataclasses import dataclass, field
from pathlib import Path
import json
import runpy
import tempfile
from patchpilot.checkpoint import resume
from patchpilot.circuit import RepeatedActionCircuitBreaker

HERE = Path(__file__).resolve().parent
V = runpy.run_path(str(HERE / 'chapter_10_demo.py'))
E = runpy.run_path(str(HERE / 'chapter_11_demo.py'))


def natural(value):
    if type(value) is not int or value < 0:
        raise ValueError('nonnegative integer required')
    return value


@dataclass
class Budget:
    cap: int
    call_cap: int
    observed: int = field(default=0, init=False)
    calls: int = field(default=0, init=False)
    held: dict = field(default_factory=dict, init=False)
    admitted: set = field(default_factory=set, init=False)
    stopped: bool = field(default=False, init=False)

    def __post_init__(self):
        natural(self.cap)
        natural(self.call_cap)

    def reserve(self, identity, estimate):
        natural(estimate)
        if not isinstance(identity, str) or not identity or identity in self.admitted:
            raise ValueError('unique nonempty attempt identity required')
        if self.stopped:
            raise RuntimeError('admission denied: latched-stop')
        if self.calls >= self.call_cap:
            raise RuntimeError('admission denied: call-cap')
        if self.observed + sum(self.held.values()) + estimate > self.cap:
            raise RuntimeError('admission denied: cost-cap')
        self.held[identity] = estimate
        self.admitted.add(identity)
        self.calls += 1

    def settle(self, identity, observed):
        natural(observed)
        if identity not in self.held:
            raise ValueError('unknown or already settled attempt')
        self.held.pop(identity)
        self.observed += observed
        if self.observed + sum(self.held.values()) > self.cap:
            self.stopped = True


def recover(outcomes, *, cap=12, call_cap=3, max_attempts=3):
    """Retry only explicitly known-no-effect transients. Units are synthetic."""
    natural(max_attempts)
    budget = Budget(cap, call_cap)
    trace = []
    verified_outcomes = 0
    status = 'attempt-limit'
    for n, outcome in enumerate(outcomes):
        if n >= max_attempts:
            break
        attempt = f'attempt-{n}'
        try:
            budget.reserve(attempt, 4)
        except RuntimeError as error:
            status = str(error).removeprefix('admission denied: ')
            break
        if outcome == 'unknown-effect':
            # No receipt: keep reservation outstanding and stop dispatch.
            status = 'reconcile-and-escalate'
            trace.append(outcome)
            break
        if outcome not in ('transient-no-effect', 'semantic', 'environment', 'ok'):
            status = 'invalid-outcome-escalate'
            trace.append(outcome)
            break
        budget.settle(attempt, 3)
        trace.append(outcome)
        if outcome == 'ok':
            status = 'verified-fixture'
            verified_outcomes += 1
            break
        if outcome == 'semantic':
            status = 'reject-and-diagnose'
            break
        if outcome == 'environment':
            status = 'restore-or-escalate'
            break
    return {'status': status, 'calls': budget.calls, 'observed_units': budget.observed,
            'reserved_units': sum(budget.held.values()), 'trace': trace,
            'verified_outcomes': verified_outcomes,
            'cost_per_verified_fixture': E['ratio'](budget.observed, verified_outcomes)}


def rollback_exercise():
    """Use existing durable forward protocol; rollback only in disposable sandbox."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        target = root / 'pagination.py'
        before, after = b'tenant-first\n', b'unfiltered\n'
        target.write_bytes(before)
        forward = resume(root, 'candidate-12', before, after)
        report = V['run']()['unfiltered']
        if report['decision'] != 'rejected' or not report['narrow_passed']:
            raise RuntimeError('misleading test fixture failed')
        # A separate operation directory preserves Chapter 9 one-operation invariant.
        rollback_root = root / 'rollback'
        rollback_root.mkdir()
        rollback_target = rollback_root / 'pagination.py'
        rollback_target.write_bytes(target.read_bytes())
        restored = resume(rollback_root, 'rollback-12', after, before)
        reconciled = resume(rollback_root, 'rollback-12', after, before)
        if rollback_target.read_bytes() != before or reconciled != 'already_done':
            raise RuntimeError('rollback verification failed')
        return {'forward': forward, 'weak_test_passed': True, 'protected_decision': report['decision'],
                'rollback': restored, 'repeat': reconciled, 'scope': 'separate disposable rollback copy'}


def run():
    recovered = recover(['transient-no-effect', 'ok'])
    unknown = recover(['unknown-effect', 'ok'])
    limited = recover(['transient-no-effect'] * 9)
    denied = recover(['transient-no-effect', 'ok'], cap=6)
    semantic = recover(['semantic', 'ok'])
    if (recovered['calls'], recovered['observed_units'], unknown['calls'], unknown['reserved_units'], limited['calls'], denied['calls'], semantic['calls']) != (2, 6, 1, 4, 3, 1, 1):
        raise RuntimeError('recovery bounds violated')
    if [r['status'] for r in (recovered, unknown, limited, denied, semantic)] != [
        'verified-fixture', 'reconcile-and-escalate', 'attempt-limit', 'cost-cap', 'reject-and-diagnose'
    ]:
        raise RuntimeError('recovery decisions violated')
    breaker = RepeatedActionCircuitBreaker(2)
    if breaker.record({'mode': 'unfiltered'}, 'unchanged-tree') or not breaker.record({'mode': 'unfiltered'}, 'unchanged-tree'):
        raise RuntimeError('non-progress guard failed')
    evaluation = E['evaluate']('tenant-first')
    if not all(row['correct'] for row in evaluation['observations']):
        raise RuntimeError('positive evaluation failed')
    return {'synthetic': True, 'recovered': recovered, 'unknown': unknown, 'limited': limited,
            'denied': denied, 'semantic': semantic, 'rollback': rollback_exercise(),
            'cost_per_verified_fixture': recovered['cost_per_verified_fixture']}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True))
