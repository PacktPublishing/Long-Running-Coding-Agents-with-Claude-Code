from pathlib import Path
import runpy
import pytest

D = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'examples/chapter_12_demo.py'))
Budget, recover = D['Budget'], D['recover']


def test_demo():
    assert D['run']()['rollback']['repeat'] == 'already_done'


@pytest.mark.parametrize('bad', [-1, True, 1.5, float('nan'), '4'])
def test_invalid_amount(bad):
    with pytest.raises(ValueError):
        Budget(bad, 3)


@pytest.mark.parametrize('optimised', [False, True])
@pytest.mark.parametrize('fault', ['decision', 'verification'])
def test_demo_rejects_faults_under_optimisation(optimised, fault):
    import subprocess
    import sys
    code = """
import runpy
D = runpy.run_path('examples/chapter_12_demo.py')
g = D['run'].__globals__
original = g['recover']
def corrupt(*a, **kw):
    result = original(*a, **kw)
    result['status'] = 'wrong-decision'
    return result
if FAULT == 'decision':
    g['recover'] = corrupt
else:
    g['V']['run'] = lambda: {'unfiltered': {'decision': 'accepted', 'narrow_passed': True}}
D['run']()
""".replace('FAULT', repr(fault))
    result = subprocess.run([sys.executable, *(['-O'] if optimised else []), '-c', code],
                            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=15)
    assert result.returncode != 0
    expected = 'recovery decisions violated' if fault == 'decision' else 'misleading test fixture failed'
    assert expected in result.stderr


def test_reservation_blocks_sequential_admission():
    b = Budget(6, 3)
    b.reserve('a', 4)
    with pytest.raises(RuntimeError):
        b.reserve('b', 4)
    assert (b.calls, b.observed, b.held) == (1, 0, {'a': 4})


def test_overrun_recorded_not_clamped():
    b = Budget(4, 3)
    b.reserve('a', 4)
    b.settle('a', 9)
    assert b.observed == 9 and b.stopped
    with pytest.raises(RuntimeError):
        b.reserve('b', 0)


def test_duplicate_settlement():
    b = Budget(4, 3)
    b.reserve('a', 4)
    b.settle('a', 3)
    with pytest.raises(ValueError):
        b.settle('a', 3)
    assert b.observed == 3


def test_invalid_settlement_retains_reservation():
    b = Budget(4, 3)
    b.reserve('a', 4)
    with pytest.raises(ValueError):
        b.settle('a', -1)
    assert b.held == {'a': 4}


@pytest.mark.parametrize('failure', ['semantic', 'environment', 'unknown-effect', 'nonsense'])
def test_no_blind_retry(failure):
    assert recover([failure, 'ok'])['calls'] == 1


def test_retry_limit_and_call_limit():
    assert recover(['transient-no-effect'] * 20)['calls'] == 3
    assert recover(['transient-no-effect'] * 20, call_cap=1)['calls'] == 1


def test_zero_budget_and_empty_plan():
    assert recover(['ok'], cap=0)['calls'] == 0
    assert recover([])['calls'] == 0


def test_accounting_categories():
    r = recover(['unknown-effect'])
    assert (r['observed_units'], r['reserved_units']) == (0, 4)
    r = recover(['transient-no-effect', 'ok'])
    assert (r['observed_units'], r['reserved_units']) == (6, 0)
