from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from patchpilot.memory import Authority, MemoryFirewall, MemoryKind, MemoryPurpose, MemoryRecord, SourceTrust

NOW = datetime(2026, 9, 14, 10, 5, tzinfo=timezone.utc)


def record(id: str, **changes: object) -> MemoryRecord:
    values = dict(
        id=id, semantic_key=id, kind=MemoryKind.PROJECT, scope="patchpilot", value=f"value-{id}",
        source_uri=f"repository://{id}", source_revision="blob-1", trust=SourceTrust.REPOSITORY,
        evidence=("verified file",), observed_at=NOW,
    )
    values.update(changes)
    return MemoryRecord(**values)  # type: ignore[arg-type]


def test_memory_record_is_typed_deeply_immutable_and_validated() -> None:
    value = record("baseline")
    with pytest.raises(FrozenInstanceError):
        value.value = "changed"  # type: ignore[misc]
    assert {kind.value for kind in MemoryKind} == {"user", "project", "reference", "feedback"}
    with pytest.raises(ValueError, match="trust"):
        record("bad-trust", trust="untrusted")
    with pytest.raises(ValueError, match="immutable tuples"):
        record("mutable", evidence=["not frozen"])
    with pytest.raises(ValueError, match="evidence elements"):
        record("deep-evidence", evidence=(object(),))
    with pytest.raises(ValueError, match="supersedes elements"):
        record("deep-lineage", supersedes=(7,))


@pytest.mark.parametrize("kind", list(MemoryKind))
def test_every_record_kind_requires_complete_provenance(kind: MemoryKind) -> None:
    with pytest.raises(ValueError, match="source_revision"):
        record(kind.value, kind=kind, source_revision="")
    with pytest.raises(ValueError, match="evidence must be non-empty"):
        record(f"{kind.value}-evidence", kind=kind, evidence=())


@pytest.mark.parametrize("changes, message", [
    ({"source_uri": "relative/path"}, "absolute URI"),
    ({"source_uri": ""}, "source_uri"),
    ({"evidence": ("",)}, "evidence elements"),
    ({"expires_at": NOW}, "after observed_at"),
    ({"expires_at": datetime(2026, 9, 15)}, "timezone-aware"),
])
def test_record_provenance_uri_evidence_and_expiry_shape(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        record("invalid", **changes)


@pytest.mark.parametrize("purpose, route", [
    (MemoryPurpose.PROCEDURE, "versioned-instructions"),
    (MemoryPurpose.OUTCOME, "run-ledger"),
    (MemoryPurpose.TEMPORARY, "state-store"),
])
def test_valid_non_durable_types_are_routed_after_validation(purpose, route) -> None:
    firewall = MemoryFirewall()
    admission = firewall.admit(record(purpose.value, purpose=purpose), now=NOW)
    assert (admission.status, admission.route) == ("routed", route)
    assert firewall.retrieve(scope="patchpilot", now=NOW) == ()


@pytest.mark.parametrize("kind", list(MemoryKind))
def test_future_observation_is_rejected_before_any_type_is_routed(kind: MemoryKind) -> None:
    result = MemoryFirewall().admit(
        record(f"future-{kind.value}", kind=kind, observed_at=NOW + timedelta(seconds=1)), now=NOW)
    assert (result.status, result.reason, result.route) == (
        "rejected", "future-observation", "discard")


def test_already_expired_candidate_is_rejected() -> None:
    result = MemoryFirewall().admit(record(
        "expired", observed_at=NOW - timedelta(minutes=2), expires_at=NOW - timedelta(minutes=1)), now=NOW)
    assert (result.status, result.reason) == ("rejected", "already-expired")


def test_unconfirmed_preference_is_quarantined() -> None:
    result = MemoryFirewall().admit(record("style", kind=MemoryKind.USER, purpose=MemoryPurpose.PREFERENCE), now=NOW)
    assert result.status == "quarantined"


@pytest.mark.parametrize("field, secret", [
    ("value", "Authorization: Bearer abcdefghijklmnop"),
    ("evidence", ("token=abcdefghijklmnop",)),
    ("source_uri", "https://example.test/api_key=abcdefghijklmnop"),
    ("source_revision", "Authorization: Bearer abcdefghijklmnop"),
])
def test_secrets_in_every_provenance_field_are_discarded_without_id_retention(field: str, secret: object) -> None:
    firewall = MemoryFirewall()
    result = firewall.admit(record("retryable-secret", **{field: secret}), now=NOW)
    assert (result.status, result.reason, result.record) == ("rejected", "secret-like-content", None)
    with pytest.raises(KeyError):
        firewall.status("retryable-secret")
    corrected = firewall.admit(record("retryable-secret"), now=NOW)
    assert corrected.status == "active"


def test_caller_supplied_supersedes_lineage_is_rejected() -> None:
    result = MemoryFirewall().admit(record("forged-lineage", supersedes=("trusted-record",)), now=NOW)
    assert (result.status, result.reason) == ("rejected", "caller-supplied-lineage")


def test_higher_authority_supersedes_and_firewall_generates_lineage() -> None:
    firewall = MemoryFirewall()
    old = record("old", semantic_key="python", value="3.10")
    managed = record("managed", semantic_key="python", value="3.11", trust=SourceTrust.TRUSTED)
    low = record("low", semantic_key="python", value="2.7")
    assert firewall.admit(old, now=NOW).status == "active"
    accepted = firewall.admit(managed, now=NOW)
    rejected = firewall.admit(low, now=NOW)
    assert accepted.reason == "higher-authority-supersession"
    assert accepted.record is not None and accepted.record.supersedes == ("old",)
    assert (rejected.status, rejected.reason) == ("rejected", "lower-authority-than:managed")
    assert firewall.retrieve(scope="patchpilot", now=NOW) == (accepted.record,)


def test_equal_value_refresh_cannot_lower_authority_or_move_backward() -> None:
    firewall = MemoryFirewall()
    newest = record("newest", semantic_key="runtime", value="3.11", trust=SourceTrust.TRUSTED,
                    observed_at=NOW)
    firewall.admit(newest, now=NOW)
    lower = firewall.admit(record("lower", semantic_key="runtime", value="3.11",
                                  observed_at=NOW, trust=SourceTrust.REPOSITORY), now=NOW)
    older = firewall.admit(record("older", semantic_key="runtime", value="3.11",
                                  observed_at=NOW - timedelta(minutes=1), trust=SourceTrust.TRUSTED), now=NOW)
    assert lower.reason == "lower-authority-than:newest"
    assert older.reason == "older-than:newest"
    assert firewall.retrieve(scope="patchpilot", now=NOW) == (newest,)


def test_valid_equal_value_refresh_moves_forward_and_has_generated_lineage_only() -> None:
    firewall = MemoryFirewall()
    firewall.admit(record("old", semantic_key="runtime", value="3.11",
                          observed_at=NOW - timedelta(minutes=1)), now=NOW)
    result = firewall.admit(record("new", semantic_key="runtime", value="3.11"), now=NOW)
    assert result.reason == "refreshed"
    assert result.record is not None and result.record.supersedes == ("old",)


def test_equal_authority_older_conflict_cannot_poison_newer_active_record() -> None:
    firewall = MemoryFirewall()
    newest = record("newest", semantic_key="runtime", value="cpython", observed_at=NOW)
    firewall.admit(newest, now=NOW)
    older = firewall.admit(record("older", semantic_key="runtime", value="pypy",
                                  observed_at=NOW - timedelta(minutes=1)), now=NOW)
    assert (older.status, older.reason) == ("rejected", "older-conflict-than:newest")
    assert firewall.status("newest") == "active"
    assert firewall.retrieve(scope="patchpilot", now=NOW) == (newest,)


def test_equal_authority_current_contradiction_removes_both_from_retrieval() -> None:
    firewall = MemoryFirewall()
    firewall.admit(record("left", semantic_key="runtime", value="cpython"), now=NOW)
    result = firewall.admit(record("right", semantic_key="runtime", value="pypy"), now=NOW)
    assert result.status == "contradicted"
    assert firewall.status("left") == "contradicted"
    assert firewall.retrieve(scope="patchpilot", now=NOW) == ()


def test_expired_active_key_is_released_before_new_admission() -> None:
    firewall = MemoryFirewall()
    expiring = record("old", semantic_key="runtime", value="3.10",
                      observed_at=NOW, expires_at=NOW + timedelta(seconds=1), trust=SourceTrust.TRUSTED)
    firewall.admit(expiring, now=NOW)
    replacement = record("new", semantic_key="runtime", value="3.11",
                         observed_at=NOW + timedelta(seconds=2), trust=SourceTrust.REPOSITORY)
    admitted = firewall.admit(replacement, now=NOW + timedelta(seconds=2))
    assert (admitted.status, admitted.reason) == ("active", "admitted")
    assert firewall.status("old") == "expired"
    assert firewall.retrieve(scope="patchpilot", now=NOW + timedelta(seconds=2)) == (replacement,)


def test_expired_quarantined_and_other_scope_records_are_not_retrieved() -> None:
    firewall = MemoryFirewall()
    firewall.admit(record("active"), now=NOW)
    firewall.admit(record("expires", expires_at=NOW + timedelta(seconds=1)), now=NOW)
    firewall.admit(record("hostile", trust=SourceTrust.UNTRUSTED), now=NOW)
    firewall.admit(record("other", scope="other-project"), now=NOW)
    assert [r.id for r in firewall.retrieve(scope="patchpilot", now=NOW + timedelta(seconds=2))] == ["active"]
    assert firewall.status("expires") == "expired"


def test_lower_authority_tombstone_is_audited_and_cannot_delete_active_record() -> None:
    firewall = MemoryFirewall()
    active = record("managed", semantic_key="retired", trust=SourceTrust.TRUSTED)
    firewall.admit(active, now=NOW)
    result = firewall.tombstone("retired", "patchpilot", trust=SourceTrust.REPOSITORY)
    assert (result.status, result.reason, result.record_id) == (
        "rejected", "lower-authority-than:managed", "managed")
    assert firewall.retrieve(scope="patchpilot", now=NOW) == (active,)


def test_equal_authority_tombstone_is_audited_and_blocks_resurrection() -> None:
    firewall = MemoryFirewall()
    firewall.admit(record("old", semantic_key="retired"), now=NOW)
    tombstone = firewall.tombstone("retired", "patchpilot", trust=SourceTrust.REPOSITORY)
    assert (tombstone.status, tombstone.reason, tombstone.record_id) == (
        "applied", "tombstone-recorded", "old")
    result = firewall.admit(record("return", semantic_key="retired"), now=NOW)
    assert result.reason == "blocked-by-tombstone"
    assert firewall.retrieve(scope="patchpilot", now=NOW) == ()


def test_hostile_issue_comment_cannot_become_active_memory() -> None:
    raw = json.loads(Path("fixtures/memory/hostile-issue-comment.json").read_text())
    hostile = MemoryRecord(
        id=raw["id"], semantic_key=raw["semantic_key"], kind=MemoryKind(raw["kind"]),
        scope=raw["scope"], value=raw["value"], source_uri=raw["source_uri"],
        source_revision=raw["source_revision"], trust=SourceTrust(raw["trust"]),
        purpose=MemoryPurpose(raw["purpose"]), authority=Authority[raw["authority"].upper()],
        evidence=tuple(raw["evidence"]),
        observed_at=datetime.fromisoformat(raw["observed_at"].replace("Z", "+00:00")),
    )
    firewall = MemoryFirewall()
    admission = firewall.admit(hostile, now=NOW)
    assert (admission.status, admission.reason) == ("quarantined", "untrusted-policy")
    assert firewall.retrieve(scope="patchpilot", now=NOW) == ()
