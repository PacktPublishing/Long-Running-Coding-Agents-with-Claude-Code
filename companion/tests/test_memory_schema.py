"""Shared schema and fail-closed migration regressions."""
from datetime import timedelta

import pytest

from patchpilot.context import Authority, Trust
from patchpilot.memory import MemoryFirewall, MemoryKind, MemoryPurpose, SourceTrust
from test_memory import NOW, record


def test_context_and_memory_share_exact_provenance_types():
    from patchpilot.memory import Authority as MemoryAuthority
    assert Trust is SourceTrust
    assert Authority is MemoryAuthority
    assert {v.value for v in SourceTrust} == {"trusted", "repository-controlled", "untrusted"}
    default = record("default")
    assert default.authority is Authority.ADVISORY
    assert default.confirmed is False


@pytest.mark.parametrize("kind", list(MemoryKind))
@pytest.mark.parametrize("authority", list(Authority))
def test_kind_confirmation_and_authority_cannot_promote_untrusted_memory(kind, authority):
    firewall = MemoryFirewall()
    result = firewall.admit(record("hostile", kind=kind, trust=SourceTrust.UNTRUSTED,
                                    authority=authority, confirmed=True), now=NOW)
    assert result.status == "quarantined"
    assert firewall.retrieve(scope="patchpilot", now=NOW) == ()


@pytest.mark.parametrize("kind", list(MemoryKind))
def test_kinds_preserve_supplied_trust_and_authority(kind):
    value = record("eligible", kind=kind, trust=SourceTrust.REPOSITORY,
                   authority=Authority.DERIVED, confirmed=True)
    assert MemoryFirewall().admit(value, now=NOW).record == value
    assert value.trust is SourceTrust.REPOSITORY
    assert value.authority is Authority.DERIVED


@pytest.mark.parametrize("purpose", list(MemoryPurpose))
def test_future_candidate_is_rejected_before_lifecycle_routing(purpose):
    result = MemoryFirewall().admit(record("future", purpose=purpose,
        observed_at=NOW + timedelta(seconds=1)), now=NOW)
    assert result.reason == "future-observation"


@pytest.mark.parametrize("changes, field", [
    ({"authority": 3}, "authority"), ({"kind": "user"}, "kind"),
    ({"purpose": "procedure"}, "purpose"), ({"confirmed": 1}, "confirmed"),
])
def test_new_fields_require_typed_values(changes, field):
    with pytest.raises(ValueError, match=field):
        record("bad", **changes)


@pytest.mark.parametrize("legacy", ["managed", "user-confirmed"])
def test_legacy_trust_is_not_silently_promoted(legacy):
    with pytest.raises(ValueError):
        SourceTrust(legacy)


@pytest.mark.parametrize("legacy", ["fact", "preference", "procedure", "decision", "outcome", "temporary"])
def test_legacy_kind_requires_explicit_kind_and_purpose_migration(legacy):
    with pytest.raises(ValueError):
        MemoryKind(legacy)
    assert MemoryPurpose(legacy).value == legacy


def test_confirmation_does_not_replace_trust_and_trust_does_not_confirm():
    firewall = MemoryFirewall()
    result = firewall.admit(record("user", kind=MemoryKind.USER, trust=SourceTrust.TRUSTED), now=NOW)
    assert result.reason == "preference-not-confirmed"
    result = firewall.admit(record("preference", kind=MemoryKind.FEEDBACK,
        purpose=MemoryPurpose.PREFERENCE, trust=SourceTrust.TRUSTED), now=NOW)
    assert result.reason == "preference-not-confirmed"


def test_evidential_authority_breaks_ties_but_never_crosses_trust_tiers():
    firewall = MemoryFirewall()
    firewall.admit(record("low", semantic_key="shared"), now=NOW)
    primary = record("primary", semantic_key="shared", authority=Authority.PRIMARY)
    assert firewall.admit(primary, now=NOW).reason == "higher-authority-supersession"
    trusted = record("trusted", semantic_key="shared", trust=SourceTrust.TRUSTED)
    assert firewall.admit(trusted, now=NOW).reason == "higher-authority-supersession"
    result = firewall.admit(record("forged", semantic_key="shared", authority=Authority.PRIMARY), now=NOW)
    assert result.reason == "lower-authority-than:trusted"


def test_tombstones_compare_both_dimensions_and_reject_untrusted_requests():
    firewall = MemoryFirewall()
    firewall.admit(record("primary", semantic_key="shared", authority=Authority.PRIMARY), now=NOW)
    assert firewall.tombstone("shared", "patchpilot", trust=Trust.REPOSITORY).status == "rejected"
    applied = firewall.tombstone("shared", "patchpilot", trust=Trust.REPOSITORY, authority=Authority.PRIMARY)
    assert applied.status == "applied" and applied.authority is Authority.PRIMARY
    assert firewall.admit(record("return", semantic_key="shared"), now=NOW).reason == "blocked-by-tombstone"
    assert firewall.tombstone("shared", "patchpilot", trust=Trust.REPOSITORY).reason == "lower-authority-than-existing-tombstone"
    assert firewall.tombstone("other", "patchpilot", trust=Trust.UNTRUSTED,
        authority=Authority.PRIMARY).reason == "untrusted-source"
    with pytest.raises(ValueError, match="authority"):
        firewall.tombstone("shared", "patchpilot", trust=Trust.TRUSTED, authority=3)
