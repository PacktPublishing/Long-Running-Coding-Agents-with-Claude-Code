import copy
from pathlib import Path
import runpy
import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'examples/chapter_11_demo.py'))


def test_local_improvement_rejected_and_general_fix_review_only():
    r = M['run']()['comparisons']
    bad = r['local-exception']
    assert bad['recovered_ids'] == ['dev-short']
    assert bad['regression_ids'] == ['reg-disclosure', 'hold-disclosure']
    assert bad['recommendation'] == 'reject'
    assert r['tenant-first']['correct'] == 5
    assert r['tenant-first']['recommendation'] == 'eligible-for-human-review'
    assert all(not v['promoted'] for v in r.values())


@pytest.mark.parametrize('field,value', [('candidate', 'stale'), ('testset', 'stale'), ('schema', '2'), ('cost', -1), ('cost_unit', 'USD'), ('evaluator', '2'), ('observations', [])])
def test_tampering_blocks(field, value):
    b, c = M['evaluate']('slice-first'), M['evaluate']('local-exception')
    c[field] = value
    with pytest.raises(ValueError):
        M['compare'](b, c)


def test_baseline_tampering_blocks():
    b = M['evaluate']('slice-first')
    b['observations'][0]['correct'] = True
    with pytest.raises(ValueError):
        M['compare'](b, M['evaluate']('local-exception'))


def test_empty_duplicate_missing_split_and_input_overlap():
    cases = M['CASES']
    duplicate = copy.deepcopy(cases)
    duplicate[-1]['id'] = duplicate[0]['id']
    overlap = copy.deepcopy(cases)
    for key in ('tenant', 'after', 'size'):
        overlap[-1][key] = overlap[0][key]
    for invalid in ([], duplicate, cases[:-2], overlap):
        with pytest.raises(ValueError):
            M['evaluate']('tenant-first', invalid)


def test_exposed_holdout_and_unknown_exposure_block():
    for exposed in (['hold-cursor'], ['missing']):
        with pytest.raises(ValueError):
            M['evaluate']('tenant-first', exposed=exposed)
    assert M['evaluate']('tenant-first', exposed=['dev-short'])


def test_changed_labels_invalidate_old_results():
    cases = copy.deepcopy(M['CASES'])
    cases[0]['expected'] = []
    with pytest.raises(ValueError):
        M['compare'](M['evaluate']('slice-first'), M['evaluate']('local-exception'), cases)


def test_zero_denominators_and_no_false_intervention():
    assert M['ratio'](0, 0) is None
    r = M['compare'](M['evaluate']('tenant-first'), M['evaluate']('tenant-first'), expected_baseline='tenant-first', expected_candidate='tenant-first')
    assert r['recovery'] is None
    assert r['intervention'] is None
    assert r['regression'] == 0


def test_unknown_mode_blocks():
    with pytest.raises(ValueError):
        M['evaluate']('invented')
