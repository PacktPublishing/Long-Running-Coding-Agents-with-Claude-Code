"""Offline verification ladder; trusted fixtures, not hostile-code containment."""
import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/patchpilot-verify/scripts/verify.py'


def decision(reports, candidate_sha256):
    """All observations must bind to this candidate and pass. No retry laundering."""
    if not isinstance(reports, (list, tuple)) or not reports:
        return 'blocked'
    if not isinstance(candidate_sha256, str) or len(candidate_sha256) != 64 or any(c not in '0123456789abcdef' for c in candidate_sha256):
        return 'blocked'
    for report in reports:
        if not isinstance(report, dict):
            return 'blocked'
        if report.get('candidate_sha256') != candidate_sha256:
            return 'blocked'
        if report.get('status') not in ('accepted', 'rejected'):
            return 'blocked'
        tests = report.get('tests')
        if not isinstance(tests, dict) or set(tests) != {'alpha-page-exact', 'stable-cursor', 'unknown-tenant'}:
            return 'blocked'
        if any(type(v) is not bool for v in tests.values()):
            return 'blocked'
        expected = all(tests.values())
        if report.get('accepted') is not expected or (report['status'] == 'accepted') != expected:
            return 'blocked'
    return 'accepted' if all(r['accepted'] for r in reports) else 'rejected'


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
