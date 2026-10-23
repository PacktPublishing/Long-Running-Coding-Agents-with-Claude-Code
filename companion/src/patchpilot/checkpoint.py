"""Single-host, trusted-directory recovery fixture; no model or remote effects."""
from __future__ import annotations

import fcntl
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile


class RecoveryBlocked(RuntimeError):
    pass


# Exact supported format, including baseline ledgers. No implicit migrations.
STEPS_SQL = "CREATE TABLE steps (id TEXT PRIMARY KEY, contract TEXT NOT NULL, pre TEXT NOT NULL, post TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('intent','done')))"
EVENTS_SQL = "CREATE TABLE events (seq INTEGER PRIMARY KEY, id TEXT NOT NULL, kind TEXT NOT NULL)"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sync_directory(path: Path) -> None:
    directory = os.open(path, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def sync_observed_target(path: Path) -> None:
    """Re-establish the flush boundary after an interrupted/failed replacement."""
    with path.open('rb') as stream:
        os.fsync(stream.fileno())
    sync_directory(path.parent)


def replace_bytes(path: Path, data: bytes) -> None:
    fd, name = tempfile.mkstemp(prefix='.patchpilot-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        sync_directory(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read_ledger(db: sqlite3.Connection) -> tuple:
    """Reject incomplete or unsupported ledgers before interpreting file state."""
    if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
        raise RecoveryBlocked('ledger integrity check failed')
    schema = db.execute("SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    if schema != [('events', EVENTS_SQL), ('steps', STEPS_SQL)]:
        raise RecoveryBlocked('unsupported or incomplete ledger schema')
    if db.execute('PRAGMA user_version').fetchone() != (0,):
        raise RecoveryBlocked('unsupported ledger version')
    rows = db.execute('SELECT id,contract,pre,post,status FROM steps').fetchall()
    if len(rows) != 1:
        raise RecoveryBlocked('one operation per directory; ledger inconsistent')
    row = rows[0]
    operation, contract, pre, post, status = row
    if not all(isinstance(x, str) and x for x in row):
        raise RecoveryBlocked('invalid ledger fields')
    if any(len(x) != 64 or any(c not in '0123456789abcdef' for c in x) for x in (pre, post)) or pre == post:
        raise RecoveryBlocked('invalid ledger digests')
    events = db.execute('SELECT seq,id,kind FROM events ORDER BY seq').fetchall()
    valid = [(1, operation, 'intent')]
    if status == 'intent':
        consistent = events == valid
    elif status == 'done':
        consistent = events in [valid + [(2, operation, result)] for result in ('written', 'reconciled')]
    else:
        consistent = False
    if not consistent:
        raise RecoveryBlocked('ledger transition history inconsistent')
    return row


def resume(root: Path, operation: str, before: bytes, after: bytes,
           *, contract: str = 'pagination-v1', crash: str = '') -> str:
    """Reconcile one fixed pagination.py replacement under a host-owned lock.

    Inputs and directory are trusted host inputs, not candidate tool arguments.
    All cooperating writers must take this same lock. SHA-256 is identity, not
    authentication. Unknown outcomes block rather than invite another write.
    """
    # Reject caller mistakes before creating a lock or an empty SQLite ledger.
    # Immutable byte strings also prevent payload mutation after identity checks.
    if type(before) is not bytes or type(after) is not bytes:
        raise ValueError('immutable byte states required')
    if type(crash) is not str or crash not in ('', 'after_intent', 'after_write'):
        raise ValueError('unknown crash boundary')
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise RecoveryBlocked('trusted directory required')
    target = root / 'pagination.py'
    for path in (target, root / 'checkpoint.sqlite3', root / '.recovery.lock'):
        if path.is_symlink():
            raise RecoveryBlocked('symlink refused')
    if not isinstance(operation, str) or not isinstance(contract, str) or not operation or not contract or before == after:
        raise ValueError('distinct states and nonempty identities required')
    with (root / '.recovery.lock').open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ledger = root / 'checkpoint.sqlite3'
        # Existence is checked under the shared lock, not before waiting for it.
        existing = ledger.exists()
        db = sqlite3.connect(ledger)
        try:
            db.execute('PRAGMA synchronous=FULL')
            identity = (contract, digest(before), digest(after))
            row = read_ledger(db) if existing else None
            observed = digest(target.read_bytes())
            if row is None:
                if observed != identity[1]:
                    raise RecoveryBlocked('initial repository divergence')
                # Schema, intent and event commit together. An interrupted empty
                # database is deliberately blocked on the next invocation.
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    db.execute(STEPS_SQL)
                    db.execute(EVENTS_SQL)
                    db.execute('INSERT INTO steps VALUES (?,?,?,?,?)', (operation, *identity, 'intent'))
                    db.execute('INSERT INTO events(id,kind) VALUES (?,?)', (operation, 'intent'))
                status = 'intent'
            else:
                if row[0] != operation or tuple(row[1:4]) != identity:
                    raise RecoveryBlocked('operation identity changed')
                status = row[4]
            if status == 'done':
                if observed != identity[2]:
                    raise RecoveryBlocked('completed repository diverged')
                return 'already_done'
            if crash == 'after_intent':
                os._exit(71)
            if observed == identity[2]:
                sync_observed_target(target)
                result = 'reconciled'
            elif observed == identity[1]:
                replace_bytes(target, after)
                if crash == 'after_write':
                    os._exit(72)
                result = 'written'
            else:
                raise RecoveryBlocked('uncertain repository state; operator required')
            with db:
                db.execute("UPDATE steps SET status='done' WHERE id=?", (operation,))
                db.execute('INSERT INTO events(id,kind) VALUES (?,?)', (operation, result))
            return result
        except sqlite3.DatabaseError as exc:
            raise RecoveryBlocked('unreadable or incompatible ledger') from exc
        finally:
            db.close()
