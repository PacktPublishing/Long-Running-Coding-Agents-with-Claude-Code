"""Recovery classifications and the zero-outcome accounting boundary."""
from pathlib import Path
import runpy

import pytest

D = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'examples/chapter_12_demo.py'))
Budget, recover = D['Budget'], D['recover']


def test_admission_reasons_and_unchanged_denied_state():
    budget = Budget(4, 3)
    with pytest.raises(RuntimeError, match='admission denied: cost-cap'):
        budget.reserve('too-large', 5)
    assert (budget.calls, budget.held) == (0, {})
    budget.reserve('overrun', 4)
    budget.settle('overrun', 9)
    with pytest.raises(RuntimeError, match='admission denied: latched-stop'):
        budget.reserve('later', 0)
    assert (budget.calls, budget.observed, budget.held) == (1, 9, {})
    assert recover(['transient-no-effect'] * 9, cap=100, call_cap=2,
                   max_attempts=9)['status'] == 'call-cap'
    assert recover(['ok'], cap=0)['status'] == 'cost-cap'


def test_failure_actions_and_unrecognized_trace():
    semantic = recover(['semantic', 'ok'])
    environment = recover(['environment', 'ok'])
    unrecognized = recover(['nonsense', 'ok'])
    assert semantic['status'] == 'reject-and-diagnose'
    assert environment['status'] == 'restore-or-escalate'
    assert unrecognized['status'] == 'invalid-outcome-escalate'
    assert unrecognized['trace'] == ['nonsense']
    assert unrecognized['reserved_units'] == 4
    assert all(row['calls'] == 1 for row in (semantic, environment, unrecognized))


def test_cost_ratio_uses_verified_outcome_count():
    recovered = recover(['transient-no-effect', 'ok'])
    failed = recover(['semantic'])
    assert (recovered['observed_units'], recovered['verified_outcomes'],
            recovered['cost_per_verified_fixture']) == (6, 1, 6.0)
    assert (failed['observed_units'], failed['verified_outcomes'],
            failed['cost_per_verified_fixture']) == (3, 0, None)
    assert recover([])['cost_per_verified_fixture'] is None
