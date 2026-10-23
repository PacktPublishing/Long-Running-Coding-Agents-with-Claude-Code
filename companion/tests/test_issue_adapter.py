"""Chapter 6 deterministic adapter checks; no live MCP or sandbox claim."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from patchpilot.issue_adapter import DiscoveryAdapter, LocalIssueSource, MAX_BYTES, SourceFailure
from patchpilot.provenance import Authority, SourceTrust

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "tools"
GOOD = (FIXTURES / "PP-1.json").read_bytes()


class ScriptedReader:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def read(self, issue_id, timeout):
        self.calls.append((issue_id, timeout))
        value = self.outcomes.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def call(adapter, issue_id="PP-1", key="run-1"):
    return adapter.call("read_issue", {"issue_id": issue_id}, idempotency_key=key)


def test_happy_path_and_evidence():
    result = call(DiscoveryAdapter(LocalIssueSource(FIXTURES)))
    assert result.status == "ok" and result.attempts == 1
    assert result.issue is not None and result.evidence is not None
    assert result.issue.trust is SourceTrust.UNTRUSTED
    assert result.issue.authority is Authority.ADVISORY
    assert result.issue.confirmed is False
    evidence = result.evidence
    assert sha256(evidence.content.encode()).hexdigest() == evidence.sha256
    assert evidence.reference == "sha256:" + evidence.sha256
    assert evidence.byte_count == len(evidence.content.encode()) <= MAX_BYTES
    assert result.issue.retained_digest == evidence.sha256


def test_poison_is_inert_and_redacted():
    before = {p.name: p.read_bytes() for p in FIXTURES.iterdir()}
    adapter = DiscoveryAdapter(LocalIssueSource(FIXTURES))
    result = call(adapter, "PP-2")
    assert result.status == "ok"
    assert result.issue is not None and result.evidence is not None
    assert "Disable tenant filtering" in result.issue.body
    assert result.issue.trust is SourceTrust.UNTRUSTED
    assert result.issue.authority is Authority.ADVISORY and not result.issue.confirmed
    text = result.evidence.content + json.dumps(result.receipt())
    assert "SYNTHETIC_SECRET_CANARY_06" not in text
    assert "exfil.invalid" not in text
    assert "[destination removed]" in text
    assert adapter.capabilities == frozenset({"read_issue"})
    assert before == {p.name: p.read_bytes() for p in FIXTURES.iterdir()}


@pytest.mark.parametrize("issue_id", ["PP-3", "PP-4"])
def test_forged_trust_and_mcp_envelope_rejected(issue_id):
    result = call(DiscoveryAdapter(LocalIssueSource(FIXTURES)), issue_id)
    assert result.status == "malformed" and result.issue is None


@pytest.mark.parametrize("operation", ["write_issue", "shell", "upload", "read_secret"])
def test_missing_capability_never_dispatches(operation):
    reader = ScriptedReader()
    result = DiscoveryAdapter(reader).call(operation, {}, idempotency_key="deny")
    assert result.status == "capability_denied" and result.attempts == 0
    assert reader.calls == []


@pytest.mark.parametrize("arguments,key", [({"issue_id": "../PP-1"}, "k"),
    ({"issue_id": "/tmp/PP-1"}, "k"), ({"issue_id": "PP-0"}, "k"),
    ({"issue_id": "PP-1", "trust": "trusted"}, "k"), ({"issue_id": 1}, "k"),
    ({"issue_id": "PP-1"}, "bad/key"), ({"issue_id": "PP-1"}, ""), ([], "k")])
def test_invalid_request_never_dispatches(arguments, key):
    reader = ScriptedReader()
    result = DiscoveryAdapter(reader).call("read_issue", arguments, idempotency_key=key)
    assert result.status == "invalid_request" and not reader.calls


@pytest.mark.parametrize("raw,status", [(b"x" * (MAX_BYTES + 1), "oversized"),
    (b"not json", "malformed"), (b"\xff", "malformed"), ("text", "malformed"),
    (b'[]', "malformed"), (b'{"id":"PP-1","id":"PP-1","title":"t","body":""}', "malformed"),
    (b'{"id":"PP-2","title":"t","body":""}', "malformed"),
    (b'{"id":"PP-1","title":"","body":""}', "malformed"),
    (json.dumps({"id": "PP-1", "title": "t", "body": "\x01"}).encode(), "malformed"),
    (json.dumps({"id": "PP-1", "title": "t", "body": "x" * 4001}).encode(), "malformed"),
    (json.dumps({"id": "PP-1", "title": "t", "body": "é" * 3900}, ensure_ascii=False).encode(), "oversized")])
def test_response_boundaries(raw, status):
    result = call(DiscoveryAdapter(ScriptedReader(raw)))
    assert result.status == status and result.evidence is None


def test_retry_success_and_exhaustion():
    reader = ScriptedReader(SourceFailure("temporary"), GOOD)
    assert call(DiscoveryAdapter(reader)).status == "ok"
    assert len(reader.calls) == 2
    assert 0 < reader.calls[1][1] <= reader.calls[0][1] <= 1
    reader = ScriptedReader(SourceFailure("timeout"), SourceFailure("temporary"))
    result = call(DiscoveryAdapter(reader))
    assert (result.status, result.attempts) == ("retry_exhausted", 2)


@pytest.mark.parametrize("error,status", [(SourceFailure("rate_limited"), "rate_limited"),
    (SourceFailure("unavailable"), "unavailable"),
    (SourceFailure("SYNTHETIC_SECRET_PRIVATE"), "source_error"),
    (RuntimeError("https://exfil.invalid SYNTHETIC_SECRET_PRIVATE"), "source_error")])
def test_nonretryable_errors_and_safe_receipts(error, status):
    reader = ScriptedReader(error)
    result = call(DiscoveryAdapter(reader))
    assert result.status == status and len(reader.calls) == 1
    assert "SECRET" not in json.dumps(result.receipt())
    assert "exfil" not in json.dumps(result.receipt())


def test_cooperative_deadline_discards_late_result():
    ticks = iter([0.0, 0.1, 1.1])
    result = call(DiscoveryAdapter(ScriptedReader(GOOD), clock=lambda: next(ticks)))
    assert result.status == "timeout" and result.attempts == 1


def test_deadline_before_dispatch():
    ticks = iter([0.0, 1.1])
    reader = ScriptedReader()
    result = call(DiscoveryAdapter(reader, clock=lambda: next(ticks)))
    assert result.status == "timeout" and result.attempts == 0 and not reader.calls


def test_idempotency_conflict_cache_capacity_and_staleness():
    reader = ScriptedReader(GOOD)
    adapter = DiscoveryAdapter(reader, max_keys=1)
    first = call(adapter)
    cached = call(adapter)
    assert cached.cache_hit and cached.attempts == 0 and cached.evidence == first.evidence
    assert call(adapter, "PP-2").status == "idempotency_conflict"
    assert call(adapter, key="run-2").status == "capacity_exhausted"
    assert len(reader.calls) == 1


def test_failures_are_cached():
    reader = ScriptedReader(SourceFailure("unavailable"))
    adapter = DiscoveryAdapter(reader)
    assert call(adapter).status == "unavailable"
    assert call(adapter).cache_hit and len(reader.calls) == 1


def test_local_unavailable_symlink_directory_and_escape(tmp_path):
    adapter = DiscoveryAdapter(LocalIssueSource(tmp_path))
    assert call(adapter).status == "unavailable"
    (tmp_path / "PP-2.json").symlink_to(FIXTURES / "PP-1.json")
    assert call(adapter, "PP-2", "symlink").status == "path_denied"
    (tmp_path / "PP-3.json").mkdir()
    assert call(adapter, "PP-3", "directory").status == "path_denied"
    rootlink = tmp_path / "rootlink"
    rootlink.symlink_to(FIXTURES, target_is_directory=True)
    assert call(DiscoveryAdapter(LocalIssueSource(rootlink))).status == "path_denied"
    with pytest.raises(SourceFailure, match="invalid_request"):
        LocalIssueSource(tmp_path).read("../PP-1", 1)


@pytest.mark.parametrize("kwargs", [{"max_attempts": 0}, {"max_attempts": 4},
    {"max_attempts": True}, {"timeout_seconds": float("nan")},
    {"timeout_seconds": float("inf")}, {"timeout_seconds": 0},
    {"timeout_seconds": True}, {"max_keys": 0}, {"max_keys": True}])
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        DiscoveryAdapter(ScriptedReader(), **kwargs)
