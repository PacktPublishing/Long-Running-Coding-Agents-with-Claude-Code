"""Deterministic, auditable context selection (Chapter 2 companion)."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from .provenance import (
    ALLOWED_AUTHORITY as _ALLOWED_AUTHORITY,
    TRUST_ORDER as _TRUST_ORDER,
    Authority,
    SourceTrust as Trust,
)
_URI = re.compile(r"[a-z][a-z0-9+.-]*://\S+")


@dataclass(frozen=True, slots=True)
class ContextItem:
    id: str
    semantic_key: str
    content: str
    item_class: str
    source_uri: str
    source_revision: str
    observed_at: datetime
    freshness_ttl_seconds: int
    scope: str
    trust: Trust
    authority: Authority
    estimated_tokens: int
    priority: int
    instruction_like: bool = False
    content_sha256: str = ""
    required: bool = False

    def __post_init__(self) -> None:
        for name in ("id", "semantic_key", "content", "item_class", "scope"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        for name in ("source_uri", "source_revision", "content_sha256"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} must be a string")
        if not isinstance(self.trust, Trust):
            raise ValueError("trust must be a Trust value")
        if not isinstance(self.authority, Authority):
            raise ValueError("authority must be an Authority value")
        if not isinstance(self.observed_at, datetime) or self.observed_at.tzinfo is None:
            raise ValueError("observed_at must be timezone-aware")
        if type(self.freshness_ttl_seconds) is not int or self.freshness_ttl_seconds <= 0:
            raise ValueError("freshness_ttl_seconds must be a positive integer")
        if type(self.estimated_tokens) is not int or self.estimated_tokens <= 0:
            raise ValueError("estimated_tokens must be a positive integer")
        if type(self.priority) is not int or self.priority < 0:
            raise ValueError("priority must be a non-negative integer")
        if type(self.instruction_like) is not bool:
            raise ValueError("instruction_like must be a bool")
        if type(self.required) is not bool:
            raise ValueError("required must be a bool")

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ContextDecision:
    item: ContextItem
    reason: str
    disposition: str

    def manifest_entry(self) -> dict[str, object]:
        return {
            "id": self.item.id,
            "semantic_key": self.item.semantic_key,
            "disposition": self.disposition,
            "reason": self.reason,
            "source_revision": self.item.source_revision or None,
            "digest": self.item.digest,
            "estimated_tokens": self.item.estimated_tokens,
            "content_characters": len(self.item.content),
            "counting_method": "caller-supplied-unvalidated",
            "required": self.item.required,
        }


@dataclass(frozen=True, slots=True)
class CompiledContext:
    included: tuple[ContextDecision, ...]
    excluded: tuple[ContextDecision, ...]
    budget: int
    compiled_at: datetime

    @property
    def selected_tokens(self) -> int:
        return sum(d.item.estimated_tokens for d in self.included)

    @property
    def text(self) -> str:
        return "\n\n".join(d.item.content for d in self.included)

    def manifest(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "compiled_at": self.compiled_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "budget": {"maximum_input_tokens": self.budget, "selected_input_tokens": self.selected_tokens},
            "included": [d.manifest_entry() for d in self.included],
            "excluded": [d.manifest_entry() for d in self.excluded],
        }

    def to_json(self) -> str:
        return json.dumps(self.manifest(), indent=2, sort_keys=True) + "\n"


class ContextCompiler:
    """Validate, de-duplicate, and budget context without model judgment."""

    def compile(self, items: Iterable[ContextItem], *, budget: int, scope: str, now: datetime) -> CompiledContext:
        if type(budget) is not int or budget <= 0:
            raise ValueError("budget must be a positive integer")
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("scope must be non-empty")
        if not isinstance(now, datetime) or now.tzinfo is None:
            raise ValueError("now must be timezone-aware")

        supplied = list(items)
        duplicate_ids = sorted(identifier for identifier, count in Counter(item.id for item in supplied).items() if count > 1)
        if duplicate_ids:
            raise ValueError(f"duplicate context id(s): {', '.join(duplicate_ids)}")

        candidates: list[ContextItem] = []
        excluded: list[ContextDecision] = []
        for item in sorted(supplied, key=lambda value: value.id):
            reason, disposition = self._invalid_reason(item, scope, now)
            if reason:
                excluded.append(ContextDecision(item, reason, disposition))
            else:
                candidates.append(item)

        winners: dict[str, ContextItem] = {}
        for item in candidates:
            previous = winners.get(item.semantic_key)
            if previous is None or self._duplicate_order(item) > self._duplicate_order(previous):
                if previous is not None:
                    excluded.append(ContextDecision(previous, f"superseded-by:{item.id}", "excluded"))
                winners[item.semantic_key] = item
            else:
                excluded.append(ContextDecision(item, f"superseded-by:{previous.id}", "excluded"))

        ordered = sorted(winners.values(), key=self._selection_order)
        # Requirements never bypass admission or semantic deduplication.
        missing = sorted(item.id for item in supplied if item.required
                         and winners.get(item.semantic_key) is not item)
        if missing:
            raise ValueError("required-evidence-unavailable:" + ",".join(missing))
        if sum(item.estimated_tokens for item in ordered if item.required) > budget:
            raise ValueError("required-evidence-exceeds-budget")
        ordered.sort(key=lambda item: not item.required)
        included: list[ContextDecision] = []
        used = 0
        for item in ordered:
            if used + item.estimated_tokens <= budget:
                included.append(ContextDecision(item, "selected", "included"))
                used += item.estimated_tokens
            else:
                excluded.append(ContextDecision(item, "token-budget-exceeded", "excluded"))
        return CompiledContext(tuple(included), tuple(sorted(excluded, key=lambda d: d.item.id)), budget, now)

    @staticmethod
    def _invalid_reason(item: ContextItem, scope: str, now: datetime) -> tuple[str, str]:
        if not item.source_uri.strip():
            return "missing-source", "rejected"
        if not _URI.fullmatch(item.source_uri):
            return "invalid-source", "rejected"
        if not item.source_revision.strip():
            return "missing-source-revision", "rejected"
        if item.authority not in _ALLOWED_AUTHORITY[item.trust]:
            return "incompatible-trust-authority", "rejected"
        if item.content_sha256 and item.content_sha256 != item.digest:
            return "digest-mismatch", "rejected"
        if item.scope not in ("global", scope):
            return "out-of-scope", "excluded"
        age = (now - item.observed_at).total_seconds()
        if age < 0 or age > item.freshness_ttl_seconds:
            return "stale", "quarantined" if item.instruction_like else "excluded"
        if item.instruction_like and item.trust is Trust.UNTRUSTED:
            return "untrusted-instruction", "quarantined"
        return "", ""

    @staticmethod
    def _duplicate_order(item: ContextItem) -> tuple[int, int, datetime, int, str]:
        # Trust is intentionally first: caller-controlled authority/priority never outranks it.
        return _TRUST_ORDER[item.trust], int(item.authority), item.observed_at, item.priority, item.id

    @staticmethod
    def _selection_order(item: ContextItem) -> tuple[int, int, int, float, str]:
        # Budget selection is trust-first, then authority, then caller priority.
        return (-_TRUST_ORDER[item.trust], -int(item.authority), -item.priority,
                -item.observed_at.timestamp(), item.id)
