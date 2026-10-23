"""Review regressions: typed evidence and the unauthenticated report boundary."""
import copy
from pathlib import Path
import runpy

import pytest

ROOT = Path(__file__).resolve().parents[1]
EVAL = runpy.run_path(str(ROOT / 'examples/chapter_11_demo.py'))
LADDER = runpy.run_path(str(ROOT / 'examples/chapter_10_demo.py'))


@pytest.mark.parametrize('side', ['baseline', 'candidate'])
@pytest.mark.parametrize('field', ['correct', 'disclosure', 'cost'])
def test_numeric_boolean_aliases_are_not_exact_evidence(side, field):
    baseline = EVAL['evaluate']('slice-first')
    candidate = EVAL['evaluate']('local-exception')
    target = baseline if side == 'baseline' else candidate
    if field == 'cost':
        target[field] = float(target[field])
    else:
        target['observations'][0][field] = int(target['observations'][0][field])
    with pytest.raises(ValueError, match='invalid evidence'):
        EVAL['compare'](baseline, candidate)


def test_json_roundtrip_keeps_valid_records():
    import json
    baseline = json.loads(json.dumps(EVAL['evaluate']('slice-first')))
    candidate = json.loads(json.dumps(EVAL['evaluate']('tenant-first')))
    result = EVAL['compare'](baseline, candidate, expected_candidate='tenant-first')
    assert result['recommendation'] == 'eligible-for-human-review'
    assert result['promoted'] is False


def test_matching_digest_forgery_remains_an_expected_false_acceptance():
    result = LADDER['run']()['unfiltered']
    genuine = result['receipt']
    assert result['decision'] == 'rejected'
    assert genuine['tests']['unknown-tenant'] is False
    forged = copy.deepcopy(genuine)
    forged['tests'] = {name: True for name in genuine['tests']}
    forged['status'] = 'accepted'
    forged['accepted'] = True
    # This is not forgery prevention: the same-user consumer trusts its producer.
    assert LADDER['decision']([forged], genuine['candidate_sha256']) == 'accepted'
