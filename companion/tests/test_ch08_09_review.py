"""Reviewer-lesson regressions: validate before I/O, bound evidence reads.

These are local fixtures, not verifier authentication or installed hook tests.
"""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from patchpilot.checkpoint import resume
from patchpilot.gates import Gate


@pytest.mark.parametrize('field,bad', [
    ('before', 'old'), ('before', None), ('before', bytearray(b'old')),
    ('after', 'new'), ('after', None), ('after', bytearray(b'new')),
    ('crash', 'after_wirte'), ('crash', None), ('crash', []),
])
def test_bad_recovery_input_has_no_filesystem_side_effect(tmp_path, field, bad):
    target = tmp_path / 'pagination.py'
    target.write_bytes(b'old')
    args = dict(root=tmp_path, operation='review', before=b'old', after=b'new', crash='')
    args[field] = bad
    with pytest.raises(ValueError):
        resume(**args)
    assert target.read_bytes() == b'old'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['pagination.py']
    # A corrected invocation must work without deleting a poisoned empty ledger.
    assert resume(tmp_path, 'review', b'old', b'new') == 'written'
    assert resume(tmp_path, 'review', b'old', b'new') == 'already_done'


def receipt(candidate, issued=100):
    return json.dumps({'candidate_digest': candidate, 'issued_at': issued,
                       'tests': [{'id': 'tenant', 'status': 'pass'}]}).encode()


def test_receipt_byte_budget_invalidates_prior_success(tmp_path):
    candidate = sha256(b'candidate').hexdigest()
    gate = Gate({'fixtures/readme.txt': 'fixture'}, ('tenant',), clock=lambda: 100)
    path = tmp_path / 'receipt.json'
    path.write_bytes(receipt(candidate))
    gate.record_receipt(path, candidate_digest=candidate)
    # Valid JSON padded beyond the byte budget must fail, not be accepted.
    path.write_bytes(receipt(candidate, 99) + b' ' * 65536)
    with pytest.raises(ValueError, match='receipt exceeds byte limit'):
        gate.record_receipt(path, candidate_digest=candidate)
    assert not gate.complete(candidate).allowed


def test_receipt_exact_byte_budget_is_accepted(tmp_path):
    candidate = sha256(b'candidate').hexdigest()
    gate = Gate({'fixtures/readme.txt': 'fixture'}, ('tenant',), clock=lambda: 100)
    payload = receipt(candidate)
    path = tmp_path / 'receipt.json'
    path.write_bytes(payload + b' ' * (65536 - len(payload)))
    gate.record_receipt(path, candidate_digest=candidate)
    assert gate.complete(candidate).allowed


def test_receipt_reads_at_most_budget_plus_one(tmp_path, monkeypatch):
    candidate = sha256(b'candidate').hexdigest()
    gate = Gate({'fixtures/readme.txt': 'fixture'}, ('tenant',), clock=lambda: 100)
    calls = []
    class Stream:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size=-1):
            calls.append(size)
            assert size == 65537, 'unbounded or incorrectly bounded evidence read'
            return b' ' * size
    monkeypatch.setattr(Path, 'open', lambda *args, **kwargs: Stream())
    with pytest.raises(ValueError, match='receipt exceeds byte limit'):
        gate.record_receipt(tmp_path / 'receipt.json', candidate_digest=candidate)
    assert calls == [65537]
