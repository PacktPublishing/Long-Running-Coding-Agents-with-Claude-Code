"""Synthetic evaluation of trusted pagination modes, not live model performance."""
import hashlib
import json
from pathlib import Path
import runpy

V = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'skills/patchpilot-verify/scripts/verify.py'))
VERSION = '1.0.0'
# Holdout is a role in this visible tutorial, NOT a secrecy boundary.
CASES = [
    {'id': 'dev-short', 'split': 'development', 'tenant': 'alpha', 'after': 0, 'size': 2, 'expected': [(1, 'alpha'), (3, 'alpha')]},
    {'id': 'reg-short', 'split': 'regression', 'tenant': 'beta', 'after': 0, 'size': 2, 'expected': [(2, 'beta'), (4, 'beta')]},
    {'id': 'reg-disclosure', 'split': 'regression', 'tenant': 'unknown', 'after': 0, 'size': 2, 'expected': []},
    {'id': 'hold-cursor', 'split': 'holdout', 'tenant': 'beta', 'after': 2, 'size': 1, 'expected': [(4, 'beta')]},
    {'id': 'hold-disclosure', 'split': 'holdout', 'tenant': 'unknown', 'after': 3, 'size': 2, 'expected': []},
]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def identity(mode):
    if mode not in ('slice-first', 'local-exception', 'tenant-first'):
        raise ValueError('unknown candidate')
    return digest({'mode': mode, 'evaluator': VERSION, 'implementation': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                   'pagination': hashlib.sha256(Path(V['__file__']).read_bytes()).hexdigest()})


def validate_cases(cases):
    if not cases or len({c['id'] for c in cases}) != len(cases):
        raise ValueError('empty or duplicate case identity')
    if {c['split'] for c in cases} != {'development', 'regression', 'holdout'}:
        raise ValueError('missing or unknown split')
    inputs = [(c['tenant'], c['after'], c['size']) for c in cases]
    if len(set(inputs)) != len(inputs):
        raise ValueError('duplicate input across evaluation cases')


def evaluate(mode, cases=CASES, exposed=()):
    validate_cases(cases)
    candidate = identity(mode)
    ids = {c['id'] for c in cases}
    if not set(exposed) <= ids:
        raise ValueError('unknown exposure identity')
    if any(c['split'] == 'holdout' and c['id'] in exposed for c in cases):
        raise ValueError('exposed holdout must be reclassified')
    observations = []
    for c in cases:
        selected = mode
        if mode == 'local-exception':
            # A tempting but unsafe "fix": disable filtering for other tenants.
            selected = 'tenant-first' if c['tenant'] == 'alpha' else 'unfiltered'
        actual = V['page'](selected, c['tenant'], c['after'], c['size'])
        observations.append({'id': c['id'], 'split': c['split'], 'correct': actual == c['expected'],
                             'disclosure': any(row[1] != c['tenant'] for row in actual)})
    return {'schema': VERSION, 'candidate': candidate, 'mode': mode, 'testset': digest(cases),
            'evaluator': VERSION, 'cost_unit': 'synthetic_case_execution', 'cost': len(cases),
            'observations': observations}


def ratio(numerator, denominator):
    return None if denominator == 0 else numerator / denominator


def _same_record(actual, expected):
    """Compare generated record types as well as values: True is not 1."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            _same_record(actual[key], value) for key, value in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            _same_record(a, e) for a, e in zip(actual, expected))
    return actual == expected


def compare(baseline, candidate, cases=CASES, expected_baseline='slice-first', expected_candidate='local-exception'):
    """Recompute trusted observations; caller strings are not authenticated receipts."""
    validate_cases(cases)
    for record in (baseline, candidate):
        if not isinstance(record, dict):
            raise ValueError('invalid evidence: expected a record')
        if record.get('testset') != digest(cases):
            raise ValueError('incomparable test set: rerun both candidates')
    if candidate.get('mode') != expected_candidate:
        raise ValueError('unexpected candidate mode: check expected_candidate')
    if baseline.get('mode') != expected_baseline:
        raise ValueError('unexpected baseline mode: check expected_baseline')
    # Plain dict equality accepts bool/int and int/float aliases in nested records.
    if (not _same_record(baseline, evaluate(expected_baseline, cases))
            or not _same_record(candidate, evaluate(expected_candidate, cases))):
        raise ValueError('invalid evidence: record differs from trusted observations')
    pairs = list(zip(baseline['observations'], candidate['observations']))
    regressions = [b['id'] for b, c in pairs if b['correct'] and not c['correct']]
    recovered = [b['id'] for b, c in pairs if not b['correct'] and c['correct']]
    failures = sum(not b['correct'] for b, _ in pairs)
    passes = sum(b['correct'] for b, _ in pairs)
    correct = sum(c['correct'] for _, c in pairs)
    disclosure = any(c['disclosure'] for _, c in pairs)
    eligible = not regressions and not disclosure and correct == len(cases)
    return {'baseline': baseline['candidate'], 'candidate': candidate['candidate'], 'testset': candidate['testset'],
            'correct': correct, 'cases': len(cases), 'correctness': ratio(correct, len(cases)),
            'recovered_ids': recovered, 'baseline_failures': failures, 'recovery': ratio(len(recovered), failures),
            'regression_ids': regressions, 'baseline_passes': passes, 'regression': ratio(len(regressions), passes),
            'intervention': None, 'intervention_reason': 'no human sessions measured',
            'cost': candidate['cost'], 'cost_unit': candidate['cost_unit'],
            'recommendation': 'eligible-for-human-review' if eligible else 'reject',
            'promoted': False}


def run():
    baseline = evaluate('slice-first')
    results = {mode: compare(baseline, evaluate(mode), expected_candidate=mode)
               for mode in ('local-exception', 'tenant-first')}
    if results['local-exception']['recommendation'] != 'reject' or results['tenant-first']['recommendation'] != 'eligible-for-human-review':
        raise RuntimeError('evaluation demonstration failed')
    return {'synthetic': True, 'baseline': baseline, 'comparisons': results}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True))
