"""Credential-free local issue discovery. No MCP transport or OS sandbox.

Trusted controller supplies the fixture root and optional test transport. Results
are in-memory, redacted observations, never permission or authenticated policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import stat
import time
from typing import Callable, Protocol

from .provenance import Authority, SourceTrust

MAX_BYTES = 8192
_ID = re.compile(r"PP-[1-9][0-9]{0,5}\Z")
_KEY = re.compile(r"[a-zA-Z0-9_-]{1,64}\Z")
_SECRET = re.compile(r"SYNTHETIC_SECRET_[A-Za-z0-9_-]+", re.IGNORECASE)
_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


class SourceFailure(Exception):
    """Fixed machine code only; do not include response text in diagnostics."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class Reader(Protocol):
    def read(self, issue_id: str, timeout: float) -> bytes: ...


class LocalIssueSource:
    """Open one regular file relative to an operator-selected root descriptor.

    Reject root/final-component symlinks and read at most MAX_BYTES + 1. The
    operator owns root ancestry; this is not protection against same-UID code.
    """

    def __init__(self, root: Path):
        self.root = Path(root)

    def read(self, issue_id: str, timeout: float) -> bytes:
        if not _ID.fullmatch(issue_id):
            raise SourceFailure("invalid_request")
        started = time.monotonic()
        root_fd = None
        fd = None
        try:
            root_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            fd = os.open(issue_id + ".json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=root_fd)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise SourceFailure("path_denied")
            data = os.read(fd, MAX_BYTES + 1)
            if time.monotonic() - started >= timeout:
                raise SourceFailure("timeout")
            return data
        except FileNotFoundError:
            raise SourceFailure("unavailable") from None
        except OSError:
            raise SourceFailure("path_denied") from None
        finally:
            if fd is not None:
                os.close(fd)
            if root_fd is not None:
                os.close(root_fd)


@dataclass(frozen=True, slots=True)
class Issue:
    issue_id: str
    title: str
    body: str
    source_uri: str
    retained_digest: str
    trust: SourceTrust = SourceTrust.UNTRUSTED
    authority: Authority = Authority.ADVISORY
    confirmed: bool = False


@dataclass(frozen=True, slots=True)
class Evidence:
    reference: str
    sha256: str
    byte_count: int
    content: str


@dataclass(frozen=True, slots=True)
class Result:
    status: str
    attempts: int
    issue: Issue | None = None
    evidence: Evidence | None = None
    cache_hit: bool = False

    def receipt(self) -> dict:
        # Deliberately excludes text, raw exceptions, issue IDs and caller keys.
        return {"status": self.status, "attempts": self.attempts,
                "cache_hit": self.cache_hit,
                "evidence_ref": self.evidence.reference if self.evidence else None,
                "evidence_bytes": self.evidence.byte_count if self.evidence else 0}


def _redact(text: str) -> str:
    return _URL.sub("[destination removed]", _SECRET.sub("[synthetic secret removed]", text))


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def _parse(raw: bytes, issue_id: str) -> tuple[Issue, Evidence]:
    if type(raw) is not bytes:
        raise SourceFailure("malformed")
    if len(raw) > MAX_BYTES:
        raise SourceFailure("oversized")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        if type(doc) is not dict or set(doc) != {"id", "title", "body"}:
            raise ValueError("schema")
        if doc["id"] != issue_id or any(type(doc[k]) is not str for k in doc):
            raise ValueError("identity")
        if not 1 <= len(doc["title"]) <= 160 or len(doc["body"]) > 4000:
            raise ValueError("length")
        if any(ord(c) < 32 and c not in "\n\t\r" for c in doc["title"] + doc["body"]):
            raise ValueError("control character")
    except (ValueError, UnicodeError, RecursionError):
        raise SourceFailure("malformed") from None
    title, body = _redact(doc["title"]), _redact(doc["body"])
    content = json.dumps({"id": issue_id, "title": title, "body": body},
                         sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    encoded = content.encode()
    if len(encoded) > MAX_BYTES:
        raise SourceFailure("oversized")
    digest = sha256(encoded).hexdigest()
    evidence = Evidence("sha256:" + digest, digest, len(encoded), content)
    issue = Issue(issue_id, title, body, "fixture://issues/" + issue_id, digest)
    return issue, evidence


class DiscoveryAdapter:
    """Only read_issue dispatch exists. Injection in body remains inert data.

    Retryable source timeout/temporary codes use a total cooperative deadline.
    A trusted Reader must honor timeout; Python cannot pre-empt an arbitrary
    injected callable. Rate limits return immediately for external scheduling.
    Cache/idempotency state is bounded, per instance, and not durable.
    """

    capabilities = frozenset({"read_issue"})

    def __init__(self, source: Reader, *, max_attempts: int = 2,
                 timeout_seconds: float = 1.0, max_keys: int = 64,
                 clock: Callable[[], float] = time.monotonic):
        if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
            raise ValueError("max_attempts must be 1..3")
        if (type(timeout_seconds) not in (int, float)
                or not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= 30):
            raise ValueError("timeout_seconds must be finite and 0..30")
        if type(max_keys) is not int or not 1 <= max_keys <= 1024:
            raise ValueError("max_keys must be 1..1024")
        self._source = source
        self._max_attempts = max_attempts
        self._timeout = timeout_seconds
        self._max_keys = max_keys
        self._clock = clock
        self._cache: dict[str, tuple[str, Result]] = {}

    def call(self, operation: str, arguments: dict, *, idempotency_key: str) -> Result:
        if (type(operation) is not str
                or operation not in self.capabilities
                or operation != "read_issue"):
            return Result("capability_denied", 0)
        if (type(arguments) is not dict or set(arguments) != {"issue_id"}
                or type(arguments.get("issue_id")) is not str
                or not _ID.fullmatch(arguments["issue_id"])
                or type(idempotency_key) is not str or not _KEY.fullmatch(idempotency_key)):
            return Result("invalid_request", 0)
        fingerprint = sha256(json.dumps([operation, arguments], sort_keys=True).encode()).hexdigest()
        if idempotency_key in self._cache:
            previous, result = self._cache[idempotency_key]
            if previous != fingerprint:
                return Result("idempotency_conflict", 0)
            return Result(result.status, 0, result.issue, result.evidence, True)
        if len(self._cache) >= self._max_keys:
            return Result("capacity_exhausted", 0)
        result = self._read(arguments["issue_id"])
        # Retain observations, including an observed absence or invalid response.
        # Scheduling/deadline refusals must leave the key available for recovery.
        if result.attempts and result.status in {"ok", "unavailable", "malformed", "oversized"}:
            self._cache[idempotency_key] = (fingerprint, result)
        return result

    def _read(self, issue_id: str) -> Result:
        deadline = self._clock() + self._timeout
        for attempt in range(1, self._max_attempts + 1):
            remaining = deadline - self._clock()
            if remaining <= 0:
                return Result("timeout", attempt - 1)
            try:
                raw = self._source.read(issue_id, remaining)
                if self._clock() >= deadline:
                    return Result("timeout", attempt)
                issue, evidence = _parse(raw, issue_id)
                return Result("ok", attempt, issue, evidence)
            except SourceFailure as error:
                code = error.code
                if code in {"timeout", "temporary"}:
                    if attempt < self._max_attempts:
                        continue
                    return Result("retry_exhausted", attempt)
                if code not in {"unavailable", "path_denied", "malformed", "oversized", "rate_limited"}:
                    code = "source_error"
                return Result(code, attempt)
            except Exception:
                return Result("source_error", attempt)
        raise RuntimeError("unreachable retry state")
