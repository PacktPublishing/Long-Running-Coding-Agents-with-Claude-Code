"""Fresh-review adversarial regressions, not producer happy paths."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from unittest.mock import patch

import pytest
from patchpilot.checkpoint import RecoveryBlocked, digest, resume

BEFORE = b'before\n'
AFTER = b'after\n'

@pytest.fixture
def root(tmp_path):
    (tmp_path / 'pagination.py').write_bytes(BEFORE)
    return tmp_path

@pytest.mark.parametrize('damage', ['drop_events', 'delete_step', 'delete_events', 'extra_step', 'wrong_event', 'bad_status'])
@pytest.mark.parametrize('observed', [BEFORE, AFTER])
def test_inconsistent_ledger_never_authorises_write(root, damage, observed):
    resume(root, 'op', BEFORE, AFTER)
    with sqlite3.connect(root / 'checkpoint.sqlite3') as db:
        if damage == 'drop_events':
            db.execute('DROP TABLE events')
        elif damage == 'delete_step':
            db.execute('DELETE FROM steps')
        elif damage == 'delete_events':
            db.execute('DELETE FROM events')
        elif damage == 'extra_step':
            db.execute("INSERT INTO steps VALUES ('other','pagination-v1',?,?,'intent')", (digest(BEFORE), digest(AFTER)))
        elif damage == 'wrong_event':
            db.execute("UPDATE events SET id='other'")
        else:
            db.execute('PRAGMA ignore_check_constraints=ON')
            db.execute("UPDATE steps SET status='unknown'")
    (root / 'pagination.py').write_bytes(observed)
    with patch('patchpilot.checkpoint.replace_bytes', side_effect=AssertionError('unsafe write')):
        with pytest.raises(RecoveryBlocked):
            resume(root, 'op', BEFORE, AFTER)
    assert (root / 'pagination.py').read_bytes() == observed


def test_empty_existing_ledger_is_not_new_run(root):
    (root / 'checkpoint.sqlite3').touch()
    with pytest.raises(RecoveryBlocked):
        resume(root, 'op', BEFORE, AFTER)


def test_reconcile_retries_failed_directory_sync(root):
    original = os.fsync
    calls = 0
    def fail_directory(fd):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError('directory sync failed')
        original(fd)
    with patch('patchpilot.checkpoint.os.fsync', side_effect=fail_directory):
        with pytest.raises(OSError):
            resume(root, 'op', BEFORE, AFTER)
    assert (root / 'pagination.py').read_bytes() == AFTER
    with patch('patchpilot.checkpoint.os.fsync', side_effect=OSError('still unavailable')):
        with pytest.raises(OSError):
            resume(root, 'op', BEFORE, AFTER)
    with sqlite3.connect(root / 'checkpoint.sqlite3') as db:
        assert db.execute('SELECT status FROM steps').fetchone() == ('intent',)
        assert db.execute('SELECT kind FROM events').fetchall() == [('intent',)]
    assert resume(root, 'op', BEFORE, AFTER) == 'reconciled'


def test_cooperating_processes_overlap_and_write_once(root):
    # Parent owns the exact lock before both workers announce their entry.
    import fcntl
    command = '''import sys
from pathlib import Path
import patchpilot.checkpoint as c
root = Path(sys.argv[1])
original = c.replace_bytes
def counted(path, data):
    with (root / 'effects').open('ab') as stream:
        stream.write(b'write\\n')
    original(path, data)
c.replace_bytes = counted
print('ready', flush=True)
print(c.resume(root, 'op', b'before\\n', b'after\\n'), flush=True)
'''
    workers = []
    try:
        with (root / '.recovery.lock').open('a+b') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            workers = [subprocess.Popen([sys.executable, '-c', command, str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
            # select bounds readiness: never leave readline as an unbounded wait.
            import select
            for child in workers:
                assert select.select([child.stdout], [], [], 10)[0]
                assert child.stdout.readline().strip() == 'ready'
                assert child.poll() is None
            assert not (root / 'effects').exists()
            fcntl.flock(lock, fcntl.LOCK_UN)
        results = []
        for child in workers:
            out, err = child.communicate(timeout=10)
            assert child.returncode == 0, err
            results.append(out.strip())
        assert sorted(results) == ['already_done', 'written']
        assert (root / 'effects').read_bytes() == b'write\n'
    finally:
        for child in workers:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
