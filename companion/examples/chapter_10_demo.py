"""Offline verification ladder; trusted fixtures, not hostile-code containment."""
import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/patchpilot-verify/scripts/verify.py'


def _digest(value):
    return (isinstance(value, str) and len(value) == 64
            and all(c in '0123456789abcdef' for c in value))


def _classify(report, candidate_sha256, reference_sha256):
    if not isinstance(report, dict):
        return 'blocked', 'report is not an object'
    if not _digest(candidate_sha256) or report.get('candidate_sha256') != candidate_sha256:
        return 'blocked', 'candidate identity is invalid or mismatched'
    if reference_sha256 is not None and (not _digest(reference_sha256)
            or report.get('reference_sha256') != reference_sha256):
        return 'blocked', 'reference identity is invalid or mismatched'
    if report.get('status') not in ('accepted', 'rejected'):
        return 'blocked', 'report status is unavailable or unsupported'
    tests = report.get('tests')
    if not isinstance(tests, dict) or set(tests) != {'alpha-page-exact', 'stable-cursor', 'unknown-tenant'}:
        return 'blocked', 'required check names are missing or unexpected'
    if any(type(v) is not bool for v in tests.values()):
        return 'blocked', 'check results must be Booleans'
    expected = all(tests.values())
    if report.get('accepted') is not expected or (report['status'] == 'accepted') != expected:
        return 'blocked', 'aggregate fields contradict check results'
    if not expected:
        failed = ', '.join(name for name, passed in tests.items() if not passed)
        return 'rejected', 'required checks failed: ' + failed
    return 'accepted', 'all required checks passed'


def decision_details(reports, candidate_sha256, reference_sha256=None, expected_runs=None):
    """Classify every report, retaining failures before considering evidence gaps."""
    observations = []
    reasons = []
    if not isinstance(reports, (list, tuple)):
        reasons.append('reports must be a list or tuple')
        reports = []
    if not reports:
        reasons.append('no reports supplied')
    if not _digest(candidate_sha256):
        reasons.append('expected candidate digest is invalid')
    if reference_sha256 is not None and not _digest(reference_sha256):
        reasons.append('expected reference digest is invalid')
    if expected_runs is not None:
        if type(expected_runs) is not int or expected_runs < 1:
            reasons.append('expected run count must be a positive integer')
        elif len(reports) != expected_runs:
            reasons.append('report count differs from expected runs')
    for index, report in enumerate(reports):
        status, reason = _classify(report, candidate_sha256, reference_sha256)
        observations.append({'index': index, 'status': status, 'reason': reason, 'report': report})
    if any(item['status'] == 'rejected' for item in observations):
        status = 'rejected'
    elif reasons or any(item['status'] == 'blocked' for item in observations):
        status = 'blocked'
    else:
        status = 'accepted'
    return {'status': status, 'reports': observations, 'reasons': reasons}


def decision(reports, candidate_sha256, reference_sha256=None, expected_runs=None):
    """Keep the original string interface for callers that only need the status."""
    return decision_details(reports, candidate_sha256, reference_sha256, expected_runs)['status']


def run():
    verifier = runpy.run_path(str(SCRIPT))
    results = {}
    for mode in ('tenant-first', 'slice-first', 'unfiltered'):
        candidate = {'mode': mode}
        report = verifier['verify']({'schema_version': '1.0.0', 'candidate': candidate,
                                     'required_test_ids': verifier['REQUIRED']})
        # Deliberately weak assertion: any result is a list. It says nothing about rows.
        narrow = isinstance(verifier['page'](mode, 'alpha', 0, 2), list)
        digest = hashlib.sha256(verifier['canonical'](candidate)).hexdigest()
        results[mode] = {'narrow_passed': narrow, 'decision': decision([report], digest), 'receipt': report}
    expected = {'tenant-first': 'accepted', 'slice-first': 'rejected', 'unfiltered': 'rejected'}
    if any(results[k]['decision'] != v or not results[k]['narrow_passed'] for k, v in expected.items()):
        raise RuntimeError('ladder demonstration contradicted its contract')
    return results


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True))
