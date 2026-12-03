"""Report aggregation preserves demonstrated failures and host expectations."""
from copy import deepcopy
from pathlib import Path
import runpy

import pytest

DEMO = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'examples/chapter_10_demo.py'))


@pytest.fixture(scope='module')
def results():
    return DEMO['run']()


@pytest.mark.parametrize('reverse', [False, True])
def test_failure_and_timeout_keep_both_observations(results, reverse):
    failed = deepcopy(results['slice-first']['receipt'])
    timeout = {'status': 'timeout', 'candidate_sha256': failed['candidate_sha256']}
    reports = [failed, timeout]
    if reverse:
        reports.reverse()
    result = DEMO['decision_details'](reports, failed['candidate_sha256'])
    assert result['status'] == 'rejected'
    assert {item['status'] for item in result['reports']} == {'rejected', 'blocked'}
    assert [item['report'] for item in result['reports']] == reports
    assert all(item['reason'] for item in result['reports'])
    assert DEMO['decision'](reports, failed['candidate_sha256']) == 'rejected'


def test_same_candidate_wrong_reference_blocks(results):
    good = deepcopy(results['tenant-first']['receipt'])
    expected = good['reference_sha256']
    good['reference_sha256'] = '0' * 64
    result = DEMO['decision_details']([good], good['candidate_sha256'], reference_sha256=expected)
    assert result['status'] == 'blocked'
    assert result['reports'][0]['reason'] == 'reference identity is invalid or mismatched'


def test_passing_subset_of_two_run_plan_blocks(results):
    good = results['tenant-first']['receipt']
    result = DEMO['decision_details']([good], good['candidate_sha256'], expected_runs=2)
    assert result['status'] == 'blocked'
    assert result['reports'][0]['status'] == 'accepted'
    assert 'report count differs from expected runs' in result['reasons']


def test_timeout_then_pass_retains_unavailable_observation(results):
    good = results['tenant-first']['receipt']
    timeout = {'status': 'timeout', 'candidate_sha256': good['candidate_sha256']}
    result = DEMO['decision_details']([timeout, good], good['candidate_sha256'], expected_runs=2)
    assert result['status'] == 'blocked'
    assert [item['status'] for item in result['reports']] == ['blocked', 'accepted']
