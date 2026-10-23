import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from unittest.mock import patch

import pytest
from patchpilot.checkpoint import RecoveryBlocked, resume

BEFORE = b'def page_size(requested):\n    return requested\n'
AFTER = b'def page_size(requested):\n    return min(requested, 100)\n'

@pytest.fixture
def root(tmp_path):
    (tmp_path / 'pagination.py').write_bytes(BEFORE)
    return tmp_path

def test_positive_and_repeat(root):
    assert resume(root, 'PP-pagination', BEFORE, AFTER) == 'written'
    with patch('patchpilot.checkpoint.replace_bytes', side_effect=AssertionError('duplicate write')):
        assert resume(root, 'PP-pagination', BEFORE, AFTER) == 'already_done'

@pytest.mark.parametrize('point,code,result', [('after_intent',71,'written'), ('after_write',72,'reconciled')])
def test_real_process_death(root, point, code, result):
    command = ('from pathlib import Path; from patchpilot.checkpoint import resume; '
               f'resume(Path({str(root)!r}), "PP-pagination", {BEFORE!r}, {AFTER!r}, crash={point!r})')
    child = subprocess.run([sys.executable, '-c', command], check=False)
    assert child.returncode == code
    if point == 'after_write':
        with patch('patchpilot.checkpoint.replace_bytes', side_effect=AssertionError('duplicate write')):
            assert resume(root, 'PP-pagination', BEFORE, AFTER) == result
    else:
        assert resume(root, 'PP-pagination', BEFORE, AFTER) == result
    assert (root / 'pagination.py').read_bytes() == AFTER
    with sqlite3.connect(root / 'checkpoint.sqlite3') as db:
        assert db.execute('SELECT kind FROM events ORDER BY seq').fetchall() == [('intent',), (result,)]

@pytest.mark.parametrize('changed', ['contract', 'payload'])
def test_identity_change_denied(root, changed):
    resume(root, 'PP-pagination', BEFORE, AFTER)
    with pytest.raises(RecoveryBlocked, match='identity'):
        resume(root, 'PP-pagination', BEFORE, AFTER if changed == 'contract' else AFTER+b'# new\n', contract='other' if changed == 'contract' else 'pagination-v1')

def test_initial_divergence(root):
    (root / 'pagination.py').write_bytes(b'unknown')
    with pytest.raises(RecoveryBlocked):
        resume(root, 'PP-pagination', BEFORE, AFTER)
    assert (root / 'pagination.py').read_bytes() == b'unknown'

def test_completed_divergence(root):
    resume(root, 'PP-pagination', BEFORE, AFTER)
    (root / 'pagination.py').write_bytes(BEFORE)
    with pytest.raises(RecoveryBlocked, match='completed'):
        resume(root, 'PP-pagination', BEFORE, AFTER)

def test_symlink_denied(root):
    target = root / 'pagination.py'
    target.unlink()
    outside = root / 'outside'
    outside.write_bytes(BEFORE)
    target.symlink_to(outside)
    with pytest.raises(RecoveryBlocked):
        resume(root, 'PP-pagination', BEFORE, AFTER)
    assert outside.read_bytes() == BEFORE

def test_second_operation_denied(root):
    resume(root, 'PP-pagination', BEFORE, AFTER)
    with pytest.raises(RecoveryBlocked):
        resume(root, 'different', AFTER, AFTER+b'pass\n')

def test_interrupted_unknown_state_blocks_without_completion(root):
    command = ('from pathlib import Path; from patchpilot.checkpoint import resume; '
               f'resume(Path({str(root)!r}), "PP-pagination", {BEFORE!r}, {AFTER!r}, crash="after_intent")')
    assert subprocess.run([sys.executable, '-c', command]).returncode == 71
    (root / 'pagination.py').write_bytes(b'third state')
    with patch('patchpilot.checkpoint.replace_bytes', side_effect=AssertionError('unsafe replay')):
        with pytest.raises(RecoveryBlocked, match='uncertain'):
            resume(root, 'PP-pagination', BEFORE, AFTER)
    assert (root / 'pagination.py').read_bytes() == b'third state'
    with sqlite3.connect(root / 'checkpoint.sqlite3') as db:
        assert db.execute('SELECT status FROM steps').fetchone() == ('intent',)
        assert db.execute('SELECT kind FROM events').fetchall() == [('intent',)]


def test_noop_denied(root):
    with pytest.raises(ValueError):
        resume(root, 'PP-pagination', BEFORE, BEFORE)
