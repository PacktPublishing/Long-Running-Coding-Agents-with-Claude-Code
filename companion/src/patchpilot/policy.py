from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from .contract import TaskContract


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    reason: str


def check_path(contract: TaskContract, candidate: str) -> PolicyDecision:
    """Apply protected-first, repository-relative prefix rules deterministically."""
    normalized = _normalize(candidate)
    if normalized is None:
        return PolicyDecision(False, "path must be a normalized repository-relative path")
    if any(_contains(rule, normalized) for rule in contract.protected_paths):
        return PolicyDecision(False, f"protected path: {normalized}")
    if not any(_contains(rule, normalized) for rule in contract.allowed_paths):
        return PolicyDecision(False, f"outside allowed paths: {normalized}")
    return PolicyDecision(True, f"allowed path: {normalized}")


def check_paths(contract: TaskContract, paths: list[str]) -> list[tuple[str, PolicyDecision]]:
    return [(path, check_path(contract, path)) for path in sorted(set(paths))]


def _normalize(value: str) -> str | None:
    if not value or "\\" in value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "." in path.parts:
        return None
    normalized = path.as_posix().rstrip("/")
    return normalized or None


def _contains(rule: str, candidate: str) -> bool:
    normalized_rule = _normalize(rule)
    return normalized_rule is not None and (
        candidate == normalized_rule or candidate.startswith(normalized_rule + "/")
    )
