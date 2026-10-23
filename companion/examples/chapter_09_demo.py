"""Offline recovery trace over the full tenant-pagination fixture, no Claude.

Run from companion: uv run --frozen python examples/chapter_09_demo.py
The disposable workspace is removed after the printed trace. This is not a
resumable general runner or an installed hook integration.
"""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from unittest.mock import patch

from patchpilot.checkpoint import digest, resume
from patchpilot.handbook_junit import required_tests_passed

REQUIRED = (
    'test_tenant_boundary::test_every_page_preserves_the_tenant_authorization_invariant',
    'test_tenant_boundary::test_unknown_tenant_cannot_observe_any_row',
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    companion = Path(__file__).resolve().parents[1]
    source = companion / 'fixtures/pagination'
    with tempfile.TemporaryDirectory(prefix='patchpilot-ch09-') as directory:
        work = Path(directory)
        fixture = work / 'fixtures/pagination'
        shutil.copytree(source, fixture, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        after = (fixture / 'pagination.py').read_bytes()
        before = after.replace(b'row.tenant_id == tenant_id and ', b'')
        require(before != after, 'negative candidate unchanged')
        (fixture / 'pagination.py').write_bytes(before)
        env = dict(os.environ, PYTHONPATH=str(work), PYTHONDONTWRITEBYTECODE='1')
        env.pop('PAGINATION_IMPLEMENTATION', None)
        env.pop('PYTEST_ADDOPTS', None)
        env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'

        def verify(name):
            report = work / (name + '.xml')
            result = subprocess.run(
                [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                 str(fixture / 'tests/acceptance'), '--rootdir', str(fixture / 'tests/acceptance'),
                 '--junitxml', str(report)],
                cwd=work, env=env, capture_output=True, text=True, timeout=20)
            passed = required_tests_passed(report.read_text(), REQUIRED)
            return result.returncode, passed

        negative = verify('before')
        require(negative == (1, False), f'negative check: {negative}')
        command = ('from pathlib import Path; from patchpilot.checkpoint import resume; '
                   f'resume(Path({str(fixture)!r}), "PP-tenant", {before!r}, {after!r}, crash="after_write")')
        killed = subprocess.run([sys.executable, '-c', command], timeout=10)
        require(killed.returncode == 72, f'crash exit: {killed.returncode}')
        with sqlite3.connect(fixture / 'checkpoint.sqlite3') as db:
            interrupted = db.execute('SELECT status FROM steps').fetchone()[0]
        require(interrupted == 'intent', f'interrupted state: {interrupted}')
        require((fixture / 'pagination.py').read_bytes() == after, 'postcondition absent')
        with patch('patchpilot.checkpoint.replace_bytes', side_effect=AssertionError('duplicate write')):
            recovered = resume(fixture, 'PP-tenant', before, after)
            repeated = resume(fixture, 'PP-tenant', before, after)
        positive = verify('after')
        require(positive == (0, True), f'acceptance check: {positive}')
        with sqlite3.connect(fixture / 'checkpoint.sqlite3') as db:
            events = db.execute('SELECT seq,id,kind FROM events ORDER BY seq').fetchall()
        require(recovered == 'reconciled' and repeated == 'already_done', 'unexpected recovery outcome')
        require(events == [(1, 'PP-tenant', 'intent'), (2, 'PP-tenant', 'reconciled')], 'unexpected event history')
        print(json.dumps({'scope': 'offline full-pagination recovery, not general loop integration',
                          'negative_exit': negative[0], 'child_exit': killed.returncode,
                          'interrupted_status': interrupted, 'recovery': recovered,
                          'repeat': repeated, 'acceptance_exit': positive[0],
                          'required_tests_passed': positive[1], 'events': events,
                          'candidate_sha256': digest(after)}, indent=2))


if __name__ == '__main__':
    main()
