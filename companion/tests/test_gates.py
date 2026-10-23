"""Adversarial checks of the teaching gate's explicit trust boundary."""
from dataclasses import FrozenInstanceError
from hashlib import sha256
import json

import pytest

from patchpilot.gates import Action, Gate, _OPERATIONS

D = sha256(b"candidate").hexdigest()
E = sha256(b"different candidate").hexdigest()


def raw(**changes):
    return {"kind": "read_fixture", "candidate_digest": D,
            "path": "fixtures/readme.txt", **changes}


@pytest.fixture
def harness():
    calls = []
    now = [100.0]
    gate = Gate({"fixtures/readme.txt": "fixture", "fixtures/other.txt": "other"},
                ("unit", "policy"), clock=lambda: now[0], observer=calls.append)
    return gate, calls, now


@pytest.mark.parametrize("change", [
    {"kind": "shell"}, {"kind": "run; curl host"}, {"kind": []},
    {"path": "/etc/passwd"}, {"path": "fixtures/../readme.txt"},
    {"path": "fixtures/./readme.txt"}, {"path": "fixtures//readme.txt"},
    {"path": "fixtures/.env"}, {"path": "fixtures/.env.local"},
    {"path": "fixtures/secrets/token"}, {"path": "fixtures/Tests/test.py"},
    {"path": "fixtures/protected-tests/check.py"}, {"path": "fixtures/test_policy.py"},
    {"path": "fixtures/key.pem"}, {"path": "fixtures/a;rm -rf x"},
    {"path": "$(id)"}, {"path": "https://example.com"},
    {"path": "//server/share"}, {"path": "C:\\secret"},
    {"path": "fixtures/%2e%2e/a"}, {"path": "fixtures/a\n"},
    {"path": "fixtures/unknown"}, {"path": None},
    {"candidate_digest": D.upper()}, {"candidate_digest": "x"},
    {"approved": True}, {"command": "echo unsafe"}, {"receipt": {}},
    {"kind": "propose_pr"},
])
def test_denial_never_dispatches(harness, change):
    gate, calls, _ = harness
    assert not gate.dispatch(raw(**change)).allowed
    assert calls == []


@pytest.mark.parametrize("value", [{}, [], None, {"kind": "verify"}])
def test_invalid_envelope(harness, value):
    gate, calls, _ = harness
    assert not gate.dispatch(value).allowed
    assert calls == []


def test_fake_operations_and_immutable_allowlist(harness):
    gate, calls, _ = harness
    assert gate.dispatch(raw()).value == "fixture"
    assert "FAKE" in gate.dispatch(raw(kind="verify")).value
    assert len(calls) == 2
    with pytest.raises(TypeError):
        _OPERATIONS["shell"] = lambda *_: "bad"
    with pytest.raises(FrozenInstanceError):
        Action.parse(raw()).path = "changed"


def test_approval_exact_digest_single_use_and_expiry(harness):
    gate, calls, now = harness
    action = Action.parse(raw(kind="propose_pr"))
    assert action.digest == Action.parse(dict(reversed(list(raw(kind="propose_pr").items())))).digest
    gate.approve(action, ttl=5)
    for changes in ({"candidate_digest": E}, {"path": "fixtures/other.txt"}):
        assert not gate.dispatch(raw(kind="propose_pr", **changes)).allowed
    assert calls == []
    assert "FAKE PR" in gate.dispatch(raw(kind="propose_pr")).value
    assert not gate.dispatch(raw(kind="propose_pr")).allowed
    gate.approve(action, ttl=5)
    now[0] = 105
    assert not gate.dispatch(raw(kind="propose_pr")).allowed
    assert len(calls) == 1
    assert Action.parse(raw()).digest != action.digest


def receipt(tmp_path, **changes):
    data = {"candidate_digest": D, "issued_at": 100,
            "tests": [{"id": "unit", "status": "pass"},
                      {"id": "policy", "status": "pass"}], **changes}
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_completion_success_and_closed(harness, tmp_path):
    gate, calls, _ = harness
    gate.record_receipt(receipt(tmp_path), candidate_digest=D)
    assert gate.complete(D).allowed
    assert not gate.complete(D).allowed
    assert not gate.dispatch(raw()).allowed
    gate.approve(Action.parse(raw(kind="propose_pr")))
    assert not gate.dispatch(raw(kind="propose_pr")).allowed
    assert calls == []


@pytest.mark.parametrize("changes", [
    {"candidate_digest": E}, {"issued_at": 40}, {"issued_at": 101},
    {"issued_at": True}, {"issued_at": float("nan")},
    {"issued_at": float("inf")}, {"tests": []}, {"tests": {}},
    {"tests": [{"id": "unit", "status": "pass"}]},
    {"tests": [{"id": "unit", "status": "pass"}] * 2},
    {"tests": [{"id": "unknown", "status": "pass"}]},
    {"tests": [{"id": "unit", "status": "skipped"}]},
    {"tests": [{"id": "unit", "status": True}]}, {"approved": True},
])
def test_invalid_receipts(harness, tmp_path, changes):
    gate, calls, _ = harness
    with pytest.raises(ValueError):
        gate.record_receipt(receipt(tmp_path, **changes), candidate_digest=D)
    assert not gate.complete(D).allowed
    assert calls == []


def test_failed_receipt_consumed_replay_rejected(harness, tmp_path):
    gate, _, _ = harness
    path = receipt(tmp_path, tests=[{"id": "unit", "status": "fail"},
                                    {"id": "policy", "status": "pass"}])
    gate.record_receipt(path, candidate_digest=D)
    assert not gate.complete(D).allowed
    with pytest.raises(ValueError, match="replay"):
        gate.record_receipt(path, candidate_digest=D)
    assert "retry" in gate.complete(D).reason
    assert "stop" in gate.complete(D).reason
    assert not gate.complete(D).allowed


def test_receipt_expiry_and_candidate_binding(harness, tmp_path):
    gate, _, now = harness
    gate.record_receipt(receipt(tmp_path), candidate_digest=D)
    assert not gate.complete(E).allowed
    now[0] = 160
    assert not gate.complete(D).allowed


def test_retry_with_fresh_evidence(harness, tmp_path):
    gate, _, _ = harness
    assert not gate.complete(D).allowed
    gate.record_receipt(receipt(tmp_path), candidate_digest=D)
    assert gate.complete(D).allowed


@pytest.mark.parametrize("text", ['{', '{"candidate_digest":"x","candidate_digest":"y"}'])
def test_malformed_replacement_invalidates_prior(harness, tmp_path, text):
    gate, _, _ = harness
    path = receipt(tmp_path)
    gate.record_receipt(path, candidate_digest=D)
    path.write_text(text)
    with pytest.raises(ValueError):
        gate.record_receipt(path, candidate_digest=D)
    assert not gate.complete(D).allowed


def test_missing_receipt_file(harness, tmp_path):
    gate, _, _ = harness
    with pytest.raises(FileNotFoundError):
        gate.record_receipt(tmp_path / "missing", candidate_digest=D)
    assert not gate.complete(D).allowed


def test_zero_retries_and_invalid_configuration():
    gate = Gate({}, ("unit",), max_retries=0)
    assert "stop" in gate.complete(D).reason
    for cap in (-1, 11, True):
        with pytest.raises(ValueError):
            Gate({}, ("unit",), max_retries=cap)
    with pytest.raises(ValueError):
        Gate({}, ("unit", "unit"))


@pytest.mark.parametrize("variant", ["reordered", "float", "both"])
def test_semantic_receipt_replay_invalidates_previous(harness, tmp_path, variant):
    gate, _, _ = harness
    path = receipt(tmp_path)
    gate.record_receipt(path, candidate_digest=D)
    data = json.loads(path.read_text())
    if variant in {"reordered", "both"}:
        data["tests"].reverse()
    if variant in {"float", "both"}:
        data["issued_at"] = 100.0
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="receipt replay"):
        gate.record_receipt(path, candidate_digest=D)
    assert not gate.complete(D).allowed


def test_retry_exhaustion_rejects_all_further_dispatch():
    calls = []
    gate = Gate({"fixtures/readme.txt": "fixture"}, ("unit",),
                max_retries=0, observer=calls.append)
    assert gate.complete(D).reason == "stop: retry cap reached"
    gate.approve(Action.parse(raw(kind="propose_pr")))
    for kind in ("read_fixture", "verify", "propose_pr"):
        assert gate.dispatch(raw(kind=kind)).reason == "stop: gate already closed"
    assert calls == []


def test_approval_deliberately_separate_from_verification(harness):
    gate, calls, _ = harness
    gate.approve(Action.parse(raw(kind="propose_pr")))
    assert gate.dispatch(raw(kind="propose_pr")).allowed
    assert not gate.complete(D).allowed
    assert len(calls) == 1

