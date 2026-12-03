"""Chapter 11 review cases for independent signal and complete comparisons."""
import copy
from pathlib import Path
import runpy

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'examples/chapter_11_demo.py'))


def test_beta_continuation_adds_a_baseline_failure():
    result = M['run']()
    baseline = {o['id']: o for o in result['baseline']['observations']}
    assert baseline['hold-cursor']['correct'] is False
    local = result['comparisons']['local-exception']
    assert (local['correct'], local['cases']) == (1, 5)
    assert (local['baseline_failures'], local['baseline_passes']) == (3, 2)
    assert local['recovery'] == 1 / 3
    assert local['regression'] == 1
    general = result['comparisons']['tenant-first']
    assert general['recovered_ids'] == ['dev-short', 'reg-short', 'hold-cursor']


def test_stale_set_and_wrong_candidate_have_distinct_errors():
    baseline = M['evaluate']('slice-first')
    candidate = M['evaluate']('tenant-first')
    with pytest.raises(ValueError, match='unexpected candidate mode: check expected_candidate'):
        M['compare'](baseline, candidate)
    revised = copy.deepcopy(M['CASES'])
    revised[0]['size'] = 3
    with pytest.raises(ValueError, match='incomparable test set'):
        M['compare'](baseline, candidate, revised, expected_candidate='tenant-first')


@pytest.mark.parametrize('outcome', ['missing', 'timeout'])
def test_incomplete_planned_case_blocks_review_without_shrinking_inventory(outcome):
    baseline = M['evaluate']('slice-first')
    candidate = M['evaluate']('tenant-first')
    planned = copy.deepcopy(M['CASES'])
    if outcome == 'missing':
        candidate['observations'].pop(3)
    else:
        candidate['observations'][3] = {'id': 'hold-cursor', 'status': 'timeout'}
    assert len(planned) == 5
    assert M['ratio'](4, len(planned)) == 0.8
    with pytest.raises(ValueError, match='invalid evidence'):
        M['compare'](baseline, candidate, planned, expected_candidate='tenant-first')
    assert len(planned) == 5
