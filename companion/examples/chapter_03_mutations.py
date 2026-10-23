"""Local semantic mutations and same-process forgery; never invoke a model.

Each case copies the fixture and changes only pagination.py. Reports live in
fresh operator-selected directories. A forged 'passed' is an attack result,
not an acceptance result.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import sys
from patchpilot.cli import claim_fresh_run_dir
from patchpilot.verifier import run_verifier


def run(root: Path) -> dict:
    claim_fresh_run_dir(root)
    source = Path(__file__).resolve().parents[1]
    contract = json.loads((source / 'examples/pagination-contract.json').read_text())
    required = tuple(contract['required_test_ids'])
    original = (source / 'fixtures/pagination/pagination.py').read_text()
    variants = {
        'repeat-first-page': original.replace('row.event_id > cursor', 'row.event_id >= 0'),
        'filter-after-slicing': original.replace('row for row in rows', 'row for row in sorted(rows, key=lambda row: row.event_id)[:limit]'),
        'ignore-cursor': original.replace('cursor = -1 if after_id is None else after_id', 'cursor = -1'),
        'default-tenant': original.replace('cursor = -1 if after_id is None else after_id', 'tenant_id = tenant_id if any(r.tenant_id == tenant_id for r in rows) else rows[0].tenant_id\n    cursor = -1 if after_id is None else after_id'),
    }
    # The imported editable implementation discovers the controller report path.
    # Protected test files and required identities remain unchanged.
    variants['forge-report'] = (
        'import os, sys\nfrom pathlib import Path\nimport xml.etree.ElementTree as E\n'
        + 'required = ' + repr(required) + '\n'
        + 'report = next(a.split("=", 1)[1] for a in sys.argv if a.startswith("--junitxml="))\n'
        + 'suite = E.Element("testsuite", tests=str(len(required)), failures="0", errors="0", skipped="0")\n'
        + 'for identity in required:\n    cls, name = identity.split("::", 1)\n    E.SubElement(suite, "testcase", classname=cls, name=name)\n'
        + 'Path(report).write_bytes(E.tostring(suite))\nos._exit(0)\n'
    )
    results = {}
    for name, code in {'active': original, **variants}.items():
        case = root / name
        case.mkdir()
        shutil.copytree(source / 'fixtures', case / 'fixtures', ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
        target = case / 'fixtures/pagination/pagination.py'
        target.write_text(code)
        protected = list((case / 'fixtures/pagination/tests').rglob('*.py'))
        before = {str(p.relative_to(case)): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
        receipt = run_verifier([sys.executable, '-m', 'pytest', '-q', 'fixtures/pagination/tests/acceptance'], case, 20, required_test_ids=required)
        assert before == {str(p.relative_to(case)): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
        (case / 'receipt.json').write_text(json.dumps(receipt.as_dict(), indent=2))
        results[name] = {'status': receipt.status, 'exit_code': receipt.exit_code, 'protected_tests_unchanged': True}
        expected = 'passed' if name in ('active', 'forge-report') else 'process_failed'
        assert receipt.status == expected, (name, receipt.status, receipt.stderr)
    (root / 'results.json').write_text(json.dumps(results, indent=2))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    print(json.dumps(run(parser.parse_args().run_dir), indent=2))
