from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Mapping


def action_fingerprint(action: Mapping[str, Any], tree_digest: str = "inert-replay") -> str:
    """Hash canonical JSON so key order cannot change an action's identity."""
    canonical = json.dumps(
        {"action": action, "tree_digest": tree_digest}, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(slots=True)
class RepeatedActionCircuitBreaker:
    threshold: int
    _counts: Counter[str] = field(default_factory=Counter, init=False)

    def __post_init__(self) -> None:
        if isinstance(self.threshold, bool) or not isinstance(self.threshold, int) or self.threshold <= 0:
            raise ValueError("threshold must be a positive integer")

    def record(self, action: Mapping[str, Any], tree_digest: str = "inert-replay") -> bool:
        """Return True when this record reaches (or exceeds) the stop threshold."""
        fingerprint = action_fingerprint(action, tree_digest)
        self._counts[fingerprint] += 1
        return self._counts[fingerprint] >= self.threshold

    def count(self, action: Mapping[str, Any], tree_digest: str = "inert-replay") -> int:
        return self._counts[action_fingerprint(action, tree_digest)]
