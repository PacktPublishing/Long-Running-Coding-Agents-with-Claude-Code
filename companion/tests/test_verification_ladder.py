"""Adversarial tests for the teaching ladder's evidence consumer."""
from copy import deepcopy
from pathlib import Path
import runpy
import pytest

DEMO = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'examples/chapter_10_demo.py'))


@pytest.fixture(scope='module')
def results():
    return DEMO['run']()


def test_narrow_pass_does_not_establish_broad_invariant(results):
    assert all(r['narrow_passed'] for r in results.values())
    assert results['tenant-first']['decision'] == 'accepted'
    assert results['slice-first']['receipt']['tests']['unknown-tenant'] is True
    assert results['slice-first']['receipt']['tests']['alpha-page-exact'] is False
    assert results['unfiltered']['receipt']['tests']['unknown-tenant'] is False


def test_stale_candidate_rejected(results):
    good = results['tenant-first']['receipt']
    assert DEMO['decision']([good], results['unfiltered']['receipt']['candidate_sha256']) == 'blocked'


@pytest.mark.parametrize('mutation', ['missing', 'extra', 'string', 'status', 'contradiction'])
def test_malformed_evidence_blocks(results, mutation):
    report = deepcopy(results['tenant-first']['receipt'])
    if mutation == 'missing':
        report['tests'].pop('unknown-tenant')
    elif mutation == 'extra':
        report['tests']['invented'] = True
    elif mutation == 'string':
        report['tests']['unknown-tenant'] = 'true'
    elif mutation == 'status':
        report['status'] = 'timeout'
    else:
        report['accepted'] = False
    assert DEMO['decision']([report], report['candidate_sha256']) == 'blocked'


@pytest.mark.parametrize('reports', [None, 1, 'report', [None], [1], ['report']])
def test_non_object_evidence_blocks(reports):
    assert DEMO['decision'](reports, 'a' * 64) == 'blocked'


@pytest.mark.parametrize('digest', [None, 1, '', 'g' * 64])
def test_invalid_expected_identity_blocks(results, digest):
    report = deepcopy(results['tenant-first']['receipt'])
    report['candidate_sha256'] = digest
    assert DEMO['decision']([report], digest) == 'blocked'


@pytest.mark.parametrize('optimised', [False, True])
def test_demo_fault_check_survives_optimisation(optimised):
    import subprocess
    import sys
    path = Path(__file__).resolve().parents[1] / 'examples/chapter_10_demo.py'
    code = ("import runpy; d=runpy.run_path(" + repr(str(path)) + "); "
            "d['run'].__globals__['decision']=lambda *a:'accepted'; d['run']()")
    command = [sys.executable] + (['-O'] if optimised else []) + ['-c', code]
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert 'ladder demonstration contradicted its contract' in result.stderr


def test_empty_evidence_blocks():
    assert DEMO['decision']([], 'a' * 64) == 'blocked'


def test_fail_then_pass_is_not_laundered(results):
    good = deepcopy(results['tenant-first']['receipt'])
    failed = deepcopy(good)
    failed.update(status='rejected', accepted=False)
    failed['tests']['stable-cursor'] = False
    assert DEMO['decision']([failed, good], good['candidate_sha256']) == 'rejected'
    assert DEMO['decision']([good, failed], good['candidate_sha256']) == 'rejected'
