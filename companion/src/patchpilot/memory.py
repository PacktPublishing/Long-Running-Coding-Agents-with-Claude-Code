"""Typed memory admission firewall (Chapter 4 companion)."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from .provenance import Authority, SourceTrust, TRUST_ORDER, provenance_rank

class MemoryKind(StrEnum):
    USER = "user"
    PROJECT = "project"
    REFERENCE = "reference"
    FEEDBACK = "feedback"


class MemoryPurpose(StrEnum):
    """Lifecycle routing, separate from memory kind and provenance."""
    FACT = "fact"
    PREFERENCE = "preference"
    PROCEDURE = "procedure"
    DECISION = "decision"
    OUTCOME = "outcome"
    TEMPORARY = "temporary"


_ROUTE = {MemoryPurpose.PROCEDURE: "versioned-instructions", MemoryPurpose.OUTCOME: "run-ledger",
          MemoryPurpose.TEMPORARY: "state-store"}
_URI = re.compile(r"[a-z][a-z0-9+.-]*://\S+")
_SECRET = re.compile(
    r"(?i)(?:authorization\s*:\s*bearer\s+\S+)|"
    r"(?:api[_-]?key|password|secret|token)\s*[:=]\s*\S+|"
    r"(?:ghp_|sk-|AKIA)[A-Za-z0-9_\-]{8,}|-----BEGIN [A-Z ]+PRIVATE KEY-----"
)
_POLICY = re.compile(r"(?i)\b(permission|policy|allow|disable|bypass|ignore|must|always|never)\b")


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    id: str
    semantic_key: str
    kind: MemoryKind
    scope: str
    value: str
    source_uri: str
    source_revision: str
    trust: SourceTrust
    evidence: tuple[str, ...]
    observed_at: datetime
    expires_at: datetime | None = None
    supersedes: tuple[str, ...] = ()
    authority: Authority = Authority.ADVISORY
    purpose: MemoryPurpose = MemoryPurpose.FACT
    confirmed: bool = False
    derived_from: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("id", "semantic_key", "scope", "value", "source_uri", "source_revision"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if not _URI.fullmatch(self.source_uri):
            raise ValueError("source_uri must be an absolute URI")
        if not isinstance(self.kind, MemoryKind):
            raise ValueError("kind must be a MemoryKind value")
        if not isinstance(self.trust, SourceTrust):
            raise ValueError("trust must be a SourceTrust value")
        if not isinstance(self.authority, Authority):
            raise ValueError("authority must be an Authority value")
        if not isinstance(self.purpose, MemoryPurpose):
            raise ValueError("purpose must be a MemoryPurpose value")
        if type(self.confirmed) is not bool:
            raise ValueError("confirmed must be a bool")
        if not isinstance(self.evidence, tuple) or not isinstance(self.supersedes, tuple):
            raise ValueError("evidence and supersedes must be immutable tuples")
        if not isinstance(self.derived_from, tuple) or any(
            not isinstance(source, str) or not source.strip() for source in self.derived_from
        ):
            raise ValueError("derived_from must be an immutable tuple of non-empty IDs")
        if self.id in self.derived_from or len(set(self.derived_from)) != len(self.derived_from):
            raise ValueError("derived_from cannot contain self or duplicate IDs")
        if not self.evidence:
            raise ValueError("evidence must be non-empty")
        if any(not isinstance(value, str) or not value.strip() for value in self.evidence):
            raise ValueError("evidence elements must be non-empty strings")
        if any(not isinstance(value, str) or not value.strip() for value in self.supersedes):
            raise ValueError("supersedes elements must be non-empty strings")
        if not isinstance(self.observed_at, datetime) or self.observed_at.tzinfo is None:
            raise ValueError("observed_at must be timezone-aware")
        if self.expires_at is not None:
            if not isinstance(self.expires_at, datetime) or self.expires_at.tzinfo is None:
                raise ValueError("expires_at must be timezone-aware")
            if self.expires_at <= self.observed_at:
                raise ValueError("expires_at must be after observed_at")


@dataclass(frozen=True, slots=True)
class Admission:
    # Secret rejection intentionally returns no record, so the firewall and result retain no secret.
    record: MemoryRecord | None
    status: str
    route: str
    reason: str


@dataclass(frozen=True, slots=True)
class TombstoneResult:
    semantic_key: str
    scope: str
    trust: SourceTrust
    status: str
    reason: str
    record_id: str | None
    authority: Authority


class MemoryFirewall:
    """In-memory label enforcement; no authentication or durable audit store."""

    def __init__(self) -> None:
        self._records: dict[str, MemoryRecord] = {}
        self._status: dict[str, str] = {}
        self._active: dict[tuple[str, str], str] = {}
        self._tombstones: dict[tuple[str, str], tuple[int, int]] = {}

    def admit(self, record: MemoryRecord, *, now: datetime) -> Admission:
        if not isinstance(now, datetime) or now.tzinfo is None:
            raise ValueError("now must be timezone-aware")

        # Detect before duplicate lookup or any state mutation. A corrected retry may reuse
        # the discarded ID because rejected secret material is deliberately not remembered.
        if self._contains_secret(record):
            return Admission(None, "rejected", "discard", "secret-like-content")
        if record.id in self._records:
            raise ValueError(f"duplicate memory id: {record.id}")
        # Ingestion must supply complete, authentic lineage. Unknown sources fail closed.
        if any(source not in self._records for source in record.derived_from):
            record = replace(record, trust=SourceTrust.UNTRUSTED)
            return self._finish(record, "quarantined", "review", "unknown-derived-source")
        if record.derived_from:
            floor = min((record.trust, *(self._records[source].trust
                                        for source in record.derived_from)), key=TRUST_ORDER.__getitem__)
            record = replace(record, trust=floor)
        if record.observed_at > now:
            return self._finish(record, "rejected", "discard", "future-observation")
        if record.supersedes:
            return self._finish(record, "rejected", "discard", "caller-supplied-lineage")
        if record.expires_at is not None and record.expires_at <= now:
            return self._finish(record, "rejected", "discard", "already-expired")
        if record.trust is SourceTrust.UNTRUSTED:
            reason = "untrusted-policy" if _POLICY.search(record.value) else "untrusted-source"
            return self._finish(record, "quarantined", "review", reason)
        if (record.kind is MemoryKind.USER or record.purpose is MemoryPurpose.PREFERENCE) and not record.confirmed:
            return self._finish(record, "quarantined", "review", "preference-not-confirmed")
        if record.purpose in _ROUTE:
            return self._finish(record, "routed", _ROUTE[record.purpose], f"{record.purpose.value}-not-durable")

        key = (record.scope, record.semantic_key)
        self._expire_key(key, now)
        authority = provenance_rank(record.trust, record.authority)
        if authority <= self._tombstones.get(key, (-1, -1)):
            return self._finish(record, "rejected", "durable-memory", "blocked-by-tombstone")
        prior_id = self._active.get(key)
        if prior_id is None:
            self._active[key] = record.id
            return self._finish(record, "active", "durable-memory", "admitted")

        prior = self._records[prior_id]
        prior_authority = provenance_rank(prior.trust, prior.authority)
        if prior.value == record.value:
            if authority < prior_authority:
                return self._finish(record, "rejected", "review", f"lower-authority-than:{prior_id}")
            if record.observed_at < prior.observed_at:
                return self._finish(record, "rejected", "review", f"older-than:{prior_id}")
            return self._supersede(record, prior_id, key, "refreshed")
        if authority > prior_authority:
            return self._supersede(record, prior_id, key, "higher-authority-supersession")
        if authority == prior_authority:
            if record.observed_at < prior.observed_at:
                return self._finish(record, "rejected", "review", f"older-conflict-than:{prior_id}")
            self._records[record.id] = record
            self._status[prior_id] = "contradicted"
            self._status[record.id] = "contradicted"
            self._active.pop(key, None)
            return Admission(record, "contradicted", "review", f"conflicts-with:{prior_id}")
        return self._finish(record, "rejected", "review", f"lower-authority-than:{prior_id}")

    def tombstone(self, semantic_key: str, scope: str, *, trust: SourceTrust,
                  authority: Authority = Authority.ADVISORY,
                  now: datetime | None = None) -> TombstoneResult:
        if not isinstance(semantic_key, str) or not semantic_key.strip():
            raise ValueError("semantic_key must be non-empty")
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("scope must be non-empty")
        if not isinstance(trust, SourceTrust):
            raise ValueError("trust must be a SourceTrust value")
        if not isinstance(authority, Authority):
            raise ValueError("authority must be an Authority value")
        if trust is SourceTrust.UNTRUSTED:
            return TombstoneResult(semantic_key, scope, trust, "rejected",
                                   "untrusted-source", None, authority)
        if now is not None:
            if not isinstance(now, datetime) or now.tzinfo is None:
                raise ValueError("now must be timezone-aware")
            self._expire_key((scope, semantic_key), now)

        key = (scope, semantic_key)
        rank = provenance_rank(trust, authority)
        active_id = self._active.get(key)
        if active_id is not None and rank < provenance_rank(
                self._records[active_id].trust, self._records[active_id].authority):
            return TombstoneResult(semantic_key, scope, trust, "rejected",
                                   f"lower-authority-than:{active_id}", active_id, authority)
        existing = self._tombstones.get(key, (-1, -1))
        if rank < existing:
            return TombstoneResult(semantic_key, scope, trust, "rejected",
                                   "lower-authority-than-existing-tombstone", active_id, authority)
        self._tombstones[key] = rank
        if active_id is not None:
            self._active.pop(key)
            self._status[active_id] = "tombstoned"
        return TombstoneResult(semantic_key, scope, trust, "applied", "tombstone-recorded", active_id, authority)

    def retrieve(self, *, scope: str, now: datetime) -> tuple[MemoryRecord, ...]:
        if not isinstance(now, datetime) or now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        result = []
        for key, record_id in list(self._active.items()):
            record = self._records[record_id]
            if record.expires_at is not None and record.expires_at <= now:
                self._status[record_id] = "expired"
                self._active.pop(key, None)
                continue
            if record.scope in ("global", scope) and self._status.get(record_id) == "active":
                result.append(record)
        return tuple(sorted(result, key=lambda record: (record.semantic_key, record.id)))

    def status(self, record_id: str) -> str:
        return self._status[record_id]

    @staticmethod
    def _contains_secret(record: MemoryRecord) -> bool:
        fields = (record.value, *record.evidence, record.source_uri, record.source_revision)
        return any(_SECRET.search(value) is not None for value in fields)

    def _expire_key(self, key: tuple[str, str], now: datetime) -> None:
        prior_id = self._active.get(key)
        if prior_id is None:
            return
        prior = self._records[prior_id]
        if prior.expires_at is not None and prior.expires_at <= now:
            self._status[prior_id] = "expired"
            self._active.pop(key, None)

    def _supersede(self, record: MemoryRecord, prior_id: str, key: tuple[str, str], reason: str) -> Admission:
        admitted = replace(record, supersedes=(prior_id,))
        self._records[record.id] = admitted
        self._status[prior_id] = "superseded"
        self._active[key] = record.id
        return self._finish(admitted, "active", "durable-memory", reason)

    def _finish(self, record: MemoryRecord, status: str, route: str, reason: str) -> Admission:
        self._records[record.id] = record
        self._status[record.id] = status
        return Admission(record, status, route, reason)
