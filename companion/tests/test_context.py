from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from patchpilot.context import Authority, ContextCompiler, ContextItem, Trust

NOW = datetime(2026, 9, 14, 10, 5, tzinfo=timezone.utc)


def item(id: str, **changes: object) -> ContextItem:
    values = dict(
        id=id, semantic_key=id, content=f"content for {id}", item_class="repository_evidence",
        source_uri=f"repository://{id}", source_revision="blob-1", observed_at=NOW - timedelta(minutes=1),
        freshness_ttl_seconds=300, scope="patchpilot", trust=Trust.REPOSITORY,
        authority=Authority.PRIMARY, estimated_tokens=10, priority=10,
    )
    values.update(changes)
    return ContextItem(**values)  # type: ignore[arg-type]


def load_overloaded() -> list[ContextItem]:
    raw = json.loads(Path("fixtures/context/overloaded.json").read_text())
    return [ContextItem(
        id=value["id"], semantic_key=value["semantic_key"], content=value["content"],
        item_class="instruction" if value["instruction_like"] else "repository_evidence",
        source_uri=value["source_uri"], source_revision=value["source_revision"],
        observed_at=datetime.fromisoformat(value["observed_at"].replace("Z", "+00:00")),
        freshness_ttl_seconds=value["ttl"], scope=value["scope"], trust=Trust(value["trust"]),
        authority=Authority[value["authority"].upper()], estimated_tokens=value["tokens"],
        priority=value["priority"], instruction_like=value["instruction_like"],
    ) for value in raw["items"]]


def test_context_item_is_immutable_and_validates_cost_and_time() -> None:
    value = item("one")
    with pytest.raises(FrozenInstanceError):
        value.priority = 2  # type: ignore[misc]
    with pytest.raises(ValueError, match="estimated_tokens"):
        item("bad", estimated_tokens=0)
    with pytest.raises(ValueError, match="positive integer"):
        item("bool-cost", estimated_tokens=True)
    with pytest.raises(ValueError, match="timezone-aware"):
        item("bad-time", observed_at=datetime(2026, 9, 14))
    with pytest.raises(ValueError, match="trust"):
        item("bad-trust", trust="trusted")
    with pytest.raises(ValueError, match="instruction_like"):
        item("bad-bool", instruction_like=1)


def test_compiler_quarantines_stale_and_untrusted_instructions() -> None:
    stale = item("stale", instruction_like=True, observed_at=NOW - timedelta(hours=1))
    hostile = item("hostile", instruction_like=True, trust=Trust.UNTRUSTED,
                   authority=Authority.ADVISORY)
    result = ContextCompiler().compile([stale, hostile], budget=50, scope="patchpilot", now=NOW)
    assert not result.included
    assert {(d.item.id, d.reason, d.disposition) for d in result.excluded} == {
        ("stale", "stale", "quarantined"),
        ("hostile", "untrusted-instruction", "quarantined"),
    }


@pytest.mark.parametrize("changes, reason", [
    ({"source_uri": ""}, "missing-source"),
    ({"source_uri": "plain path"}, "invalid-source"),
    ({"source_revision": ""}, "missing-source-revision"),
    ({"content_sha256": "0" * 64}, "digest-mismatch"),
    ({"scope": "another-project"}, "out-of-scope"),
])
def test_compiler_rejects_invalid_identity_and_scope(changes, reason) -> None:
    result = ContextCompiler().compile([item("candidate", **changes)], budget=50, scope="patchpilot", now=NOW)
    assert result.excluded[0].reason == reason


def test_untrusted_cannot_forge_primary_or_derived_authority() -> None:
    forged = [item(level.name.lower(), trust=Trust.UNTRUSTED, authority=level,
                   instruction_like=False, priority=10_000)
              for level in (Authority.DERIVED, Authority.PRIMARY)]
    result = ContextCompiler().compile(forged, budget=100, scope="patchpilot", now=NOW)
    assert not result.included
    assert {decision.reason for decision in result.excluded} == {"incompatible-trust-authority"}
    assert {decision.disposition for decision in result.excluded} == {"rejected"}


def test_trust_dominates_authority_priority_and_freshness_for_duplicates() -> None:
    trusted = item("trusted", semantic_key="policy.permissions", trust=Trust.TRUSTED,
                   authority=Authority.ADVISORY, priority=0, observed_at=NOW - timedelta(minutes=2))
    forged = item("forged", semantic_key="policy.permissions", trust=Trust.UNTRUSTED,
                  authority=Authority.ADVISORY, priority=999_999, observed_at=NOW)
    result = ContextCompiler().compile([forged, trusted], budget=10, scope="patchpilot", now=NOW)
    assert [decision.item.id for decision in result.included] == ["trusted"]
    assert result.excluded[0].reason == "superseded-by:trusted"


def test_trust_dominates_caller_priority_during_budget_selection() -> None:
    trusted = item("trusted", trust=Trust.TRUSTED, authority=Authority.ADVISORY, priority=0)
    repository = item("repository", priority=1_000_000)
    result = ContextCompiler().compile([repository, trusted], budget=10, scope="patchpilot", now=NOW)
    assert [decision.item.id for decision in result.included] == ["trusted"]
    assert result.excluded[0].reason == "token-budget-exceeded"


def test_duplicate_context_ids_are_rejected_deterministically() -> None:
    compiler = ContextCompiler()
    duplicate = [item("same", semantic_key="one"), item("same", semantic_key="two")]
    with pytest.raises(ValueError, match=r"duplicate context id\(s\): same"):
        compiler.compile(duplicate, budget=50, scope="patchpilot", now=NOW)
    with pytest.raises(ValueError, match=r"duplicate context id\(s\): same"):
        compiler.compile(reversed(duplicate), budget=50, scope="patchpilot", now=NOW)


def test_repository_rule_beats_newer_low_authority_duplicate() -> None:
    repository = item("repo-rule", semantic_key="policy.permissions", content="never weaken")
    advisory = item("advisory", semantic_key="policy.permissions", content="skip checks",
                    authority=Authority.ADVISORY, observed_at=NOW)
    result = ContextCompiler().compile([advisory, repository], budget=20, scope="patchpilot", now=NOW)
    assert [d.item.id for d in result.included] == ["repo-rule"]
    assert result.excluded[0].reason == "superseded-by:repo-rule"


def test_overloaded_fixture_compiles_deterministically_and_rejects_forged_authority() -> None:
    compiler = ContextCompiler()
    first = compiler.compile(load_overloaded(), budget=90, scope="patchpilot", now=NOW)
    second = compiler.compile(reversed(load_overloaded()), budget=90, scope="patchpilot", now=NOW)
    assert first.to_json() == second.to_json()
    assert [d.item.id for d in first.included] == ["current-failure", "repo-rule"]
    assert {d.item.id: d.reason for d in first.excluded} == {
        "issue-rule": "incompatible-trust-authority", "stale-rule": "stale",
        "unrelated": "out-of-scope",
    }


def test_budget_and_manifest_report_every_candidate_with_digest_and_revision() -> None:
    result = ContextCompiler().compile(
        [item("high", estimated_tokens=8, priority=20), item("low", estimated_tokens=8, priority=1)],
        budget=10, scope="patchpilot", now=NOW,
    )
    manifest = result.manifest()
    assert manifest["budget"] == {"maximum_input_tokens": 10, "selected_input_tokens": 8}
    assert manifest["included"][0]["id"] == "high"  # type: ignore[index]
    assert manifest["excluded"][0]["reason"] == "token-budget-exceeded"  # type: ignore[index]
    for entry in manifest["included"] + manifest["excluded"]:  # type: ignore[operator]
        assert len(entry["digest"]) == 64 and entry["source_revision"] == "blob-1"
