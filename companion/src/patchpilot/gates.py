"""Bounded teaching gate; NOT a sandbox or a Claude runtime.

Candidate input enters only through dispatch()/complete(). The hosting caller must
keep this object, approve(), and record_receipt() outside candidate control.
Python object privacy is not a security boundary. Receipts attest only what the
trusted local verifier reports; candidate-supplied JSON is never evidence.
No operation here executes shell commands, performs network IO, or opens a PR.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from types import MappingProxyType
from typing import Callable, Literal, Mapping

Kind = Literal["read_fixture", "verify", "propose_pr"]
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_PATH = re.compile(r"[A-Za-z0-9_./-]+\Z")
_PROTECTED = {"tests", "test", "protected_tests", "protected-tests", "secrets",
              "secret", "credentials", ".git", ".ssh", ".aws"}


def _digest(value: str) -> str:
    if type(value) is not str or not _HEX.fullmatch(value):
        raise ValueError("expected lowercase SHA-256 digest")
    return value


def _path(value: str) -> str:
    if type(value) is not str or not _PATH.fullmatch(value):
        raise ValueError("unsafe path")
    parts = value.split("/")
    if any(p in {"", ".", ".."} for p in parts):
        raise ValueError("noncanonical path")
    for p in parts:
        lower = p.lower()
        if (lower in _PROTECTED or lower.startswith((".env", "test_"))
                or lower.endswith(("_test.py", ".pem", ".key"))):
            raise ValueError("secret or protected-test path")
    return value


@dataclass(frozen=True)
class Action:
    kind: Kind
    candidate_digest: str
    path: str

    def __post_init__(self) -> None:
        if type(self.kind) is not str or self.kind not in _OPERATIONS:
            raise ValueError("unknown operation")
        _digest(self.candidate_digest)
        _path(self.path)
        if not self.path.startswith("fixtures/"):
            raise ValueError("only repository fixture paths permitted")

    @classmethod
    def parse(cls, raw: object) -> Action:
        if type(raw) is not dict or set(raw) != {"kind", "candidate_digest", "path"}:
            raise ValueError("exact action fields required")
        return cls(**raw)

    @property
    def digest(self) -> str:
        canonical = json.dumps({"kind": self.kind, "candidate_digest": self.candidate_digest,
                                "path": self.path}, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=True)
        return sha256(canonical.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    reason: str
    value: str | None = None


def _read(action: Action, fixture: str) -> str:
    return fixture


def _verify(action: Action, fixture: str) -> str:
    return "FAKE protected verification requested; trusted receipt still required"


def _pr(action: Action, fixture: str) -> str:
    return f"FAKE PR proposal for {action.path} ({action.candidate_digest})"


_OPERATIONS = MappingProxyType({"read_fixture": _read, "verify": _verify, "propose_pr": _pr})


class Gate:
    """Trusted host owns fixtures, clock, test IDs, approvals, and receipts.

    Fixtures are in-memory repository snapshots, not filesystem paths. The
    observer is a trusted test spy called only when a fake operation dispatches.
    Approval and completion evidence are consumed even on a failing attempt.
    """

    def __init__(self, fixtures: Mapping[str, str], required_ids: tuple[str, ...], *,
                 clock: Callable[[], float] = time.time, receipt_ttl: float = 60,
                 max_retries: int = 2,
                 observer: Callable[[Action], None] | None = None) -> None:
        if (not required_ids or any(type(i) is not str or not i for i in required_ids)
                or len(set(required_ids)) != len(required_ids)):
            raise ValueError("unique nonempty required IDs needed")
        if type(max_retries) is not int or not 0 <= max_retries <= 10:
            raise ValueError("retry cap must be 0..10")
        if type(receipt_ttl) not in (int, float) or not 0 < receipt_ttl <= 3600:
            raise ValueError("receipt TTL must be 0..3600 seconds")
        snapshot = dict(fixtures)
        for path, content in snapshot.items():
            _path(path)
            if not path.startswith("fixtures/") or type(content) is not str:
                raise ValueError("invalid fixture")
        self._fixtures = MappingProxyType(snapshot)
        self._required = frozenset(required_ids)
        self._clock = clock
        self._ttl = receipt_ttl
        self._cap = max_retries
        self._observer = observer
        self._approvals: dict[str, float] = {}
        self._receipts: dict[str, tuple[float, bool]] = {}
        self._seen_receipts: set[str] = set()
        self._attempts = 0
        self._stopped = False

    def approve(self, action: Action, *, ttl: float = 30) -> None:
        """TRUSTED HOST ONLY: approve this exact canonical action once."""
        action = Action.parse({"kind": action.kind, "path": action.path,
                               "candidate_digest": action.candidate_digest})
        if action.kind != "propose_pr" or type(ttl) not in (int, float) or not 0 < ttl <= 300:
            raise ValueError("invalid approval")
        self._approvals[action.digest] = self._clock() + ttl

    def dispatch(self, raw: Mapping[str, object]) -> GateDecision:
        if self._stopped:
            return GateDecision(False, "stop: gate already closed")
        try:
            action = Action.parse(raw)
        except (ValueError, TypeError):
            return GateDecision(False, "invalid action")
        if action.path not in self._fixtures:
            return GateDecision(False, "unknown fixture")
        if action.kind == "propose_pr":
            expiry = self._approvals.pop(action.digest, None)
            if expiry is None or self._clock() >= expiry:
                return GateDecision(False, "missing or expired approval")
        if self._observer is not None:
            self._observer(action)
        return GateDecision(True, "fake operation dispatched",
                            _OPERATIONS[action.kind](action, self._fixtures[action.path]))

    def record_receipt(self, path: Path, *, candidate_digest: str) -> None:
        """TRUSTED HOST ONLY: ingest verifier-owned local JSON, never candidate JSON.

        The host supplies the digest of the actual candidate it verified. The
        local receipt path must also be host-owned. A replacement invalidates any
        earlier receipt before parsing, so malformed evidence cannot preserve it.
        """
        candidate_digest = _digest(candidate_digest)
        self._receipts.pop(candidate_digest, None)

        def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate JSON key")
                result[key] = value
            return result

        # Bound the read itself, not a stat result that can become stale.
        # This caps ordinary file input, not FIFO waits or hostile filesystem races.
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError("receipt exceeds byte limit")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        if type(data) is not dict or set(data) != {"candidate_digest", "issued_at", "tests"}:
            raise ValueError("invalid receipt fields")
        if data["candidate_digest"] != candidate_digest:
            raise ValueError("wrong candidate")
        issued = data["issued_at"]
        now = self._clock()
        if type(issued) not in (int, float) or not now - self._ttl < issued <= now:
            raise ValueError("stale or future receipt")
        tests = data["tests"]
        if type(tests) is not list:
            raise ValueError("invalid tests")
        seen: set[str] = set()
        passed = True
        for test in tests:
            if type(test) is not dict or set(test) != {"id", "status"}:
                raise ValueError("invalid test entry")
            ident, status = test["id"], test["status"]
            if type(ident) is not str or ident not in self._required or ident in seen:
                raise ValueError("unknown or duplicate test ID")
            if type(status) is not str or status not in {"pass", "fail"}:
                raise ValueError("unknown status")
            seen.add(ident)
            passed = passed and status == "pass"
        if seen != self._required:
            raise ValueError("missing required tests")
        # Acceptance ignores test ordering and int/float spelling of a timestamp.
        # Decimal(str(...)) avoids rounding distinct large integers through float.
        from decimal import Decimal
        canonical = {**data, "issued_at": str(Decimal(str(issued)).normalize()),
                     "tests": sorted(tests, key=lambda test: test["id"])}
        identity = sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if identity in self._seen_receipts:
            raise ValueError("receipt replay")
        self._seen_receipts.add(identity)
        self._receipts[candidate_digest] = (issued + self._ttl, passed)

    def complete(self, candidate_digest: str) -> GateDecision:
        """One initial attempt plus capped retries; evidence is single use."""
        if self._stopped:
            return GateDecision(False, "stop: gate already closed")
        self._attempts += 1
        try:
            receipt = self._receipts.pop(_digest(candidate_digest), None)
        except ValueError:
            receipt = None
        if receipt is not None and self._clock() < receipt[0] and receipt[1]:
            self._stopped = True
            return GateDecision(True, "complete: required local tests passed")
        self._stopped = self._attempts >= 1 + self._cap
        return GateDecision(False, "stop: retry cap reached" if self._stopped else
                            "retry: missing, expired, or failing receipt")
