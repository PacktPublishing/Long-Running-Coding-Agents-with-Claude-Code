from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


@dataclass(frozen=True, slots=True)
class TaskContract:
    """The immutable boundary supplied to one PatchPilot run."""

    objective: str
    allowed_paths: tuple[str, ...]
    protected_paths: tuple[str, ...]
    verifier_commands: tuple[tuple[str, ...], ...]
    max_iterations: int
    max_elapsed_seconds: float
    max_repeated_action: int
    command_timeout_seconds: float = 10.0
    required_test_ids: tuple[str, ...] = ()
    max_model_spend_usd: float = 0.0
    escalation_owner: str = "repository-maintainer"

    def __post_init__(self) -> None:
        for name in ("max_iterations", "max_repeated_action"):
            _positive_int(getattr(self, name), name)
        for name in ("max_elapsed_seconds", "command_timeout_seconds"):
            _positive_number(getattr(self, name), name)
        value = self.max_model_spend_usd
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value < 0):
            raise ValueError("max_model_spend_usd must be a finite non-negative number")
        if not isinstance(self.escalation_owner, str) or not self.escalation_owner.strip():
            raise ValueError("escalation_owner must be a non-empty string")
        if (not isinstance(self.required_test_ids, tuple)
                or any(not isinstance(item, str) or not item.strip() for item in self.required_test_ids)
                or len(set(self.required_test_ids)) != len(self.required_test_ids)):
            raise ValueError("required_test_ids must contain distinct non-empty strings")

    def admit_model_budget(self, requested_usd: float) -> float:
        """Admit one requested CLI allowance, not a measured billing charge.

        Zero disables model admission. A multi-call runner needs separate spend
        accounting; repeated calls to this method do not reserve funds.
        """
        amount = _positive_number(requested_usd, "requested_usd")
        if amount > self.max_model_spend_usd:
            raise ValueError("model budget exceeds max_model_spend_usd; escalate to " + self.escalation_owner)
        return amount

    @classmethod
    def from_json(cls, path: str | Path) -> "TaskContract":
        raw: Any = json.loads(
            Path(path).read_text(encoding="utf-8"), parse_constant=_reject_constant
        )
        if not isinstance(raw, dict):
            raise ValueError("contract must be a JSON object")
        required = {
            "objective", "allowed_paths", "protected_paths", "verifier_commands",
            "max_iterations", "max_elapsed_seconds", "max_repeated_action",
            "max_model_spend_usd", "escalation_owner",
        }
        missing = sorted(required - raw.keys())
        unknown = sorted(raw.keys() - required - {"command_timeout_seconds", "required_test_ids"})
        if missing or unknown:
            details = []
            if missing:
                details.append(f"missing fields: {', '.join(missing)}")
            if unknown:
                details.append(f"unknown fields: {', '.join(unknown)}")
            raise ValueError("; ".join(details))

        objective = raw["objective"]
        if not isinstance(objective, str) or not objective.strip():
            raise ValueError("objective must be a non-empty string")
        allowed = _path_list(raw["allowed_paths"], "allowed_paths", allow_empty=False)
        protected = _path_list(raw["protected_paths"], "protected_paths")
        commands = raw["verifier_commands"]
        if not isinstance(commands, list) or not commands:
            raise ValueError("verifier_commands must be a non-empty array")
        frozen_commands = tuple(
            _command(command, index) for index, command in enumerate(commands)
        )
        timeout = _positive_number(raw.get("command_timeout_seconds", 10), "command_timeout_seconds")
        elapsed = _positive_number(raw["max_elapsed_seconds"], "max_elapsed_seconds")
        if timeout >= elapsed:
            raise ValueError("command_timeout_seconds must be less than max_elapsed_seconds")
        return cls(
            max_model_spend_usd=raw["max_model_spend_usd"],
            escalation_owner=raw["escalation_owner"],
            command_timeout_seconds=timeout,
            required_test_ids=_string_list(raw.get("required_test_ids", []), "required_test_ids"),
            objective=objective,
            allowed_paths=allowed,
            protected_paths=protected,
            verifier_commands=frozen_commands,
            max_iterations=_positive_int(raw["max_iterations"], "max_iterations"),
            max_elapsed_seconds=_positive_number(raw["max_elapsed_seconds"], "max_elapsed_seconds"),
            max_repeated_action=_positive_int(
                raw["max_repeated_action"], "max_repeated_action"
            ),
        )


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number is not allowed: {value}")


def _string_list(value: Any, field: str, *, allow_empty: bool = True) -> tuple[str, ...]:
    if not isinstance(value, list) or (not allow_empty and not value):
        qualifier = "non-empty " if not allow_empty else ""
        raise ValueError(f"{field} must be a {qualifier}array of strings")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"{field} must contain non-empty strings")
    return tuple(value)


def _path_list(value: Any, field: str, *, allow_empty: bool = True) -> tuple[str, ...]:
    items = _string_list(value, field, allow_empty=allow_empty)
    for item in items:
        path = PurePosixPath(item)
        normalized = path.as_posix().rstrip("/")
        if (
            "\\" in item
            or path.is_absolute()
            or ".." in path.parts
            or "." in path.parts
            or normalized != item
        ):
            raise ValueError(f"{field} must contain normalized repository-relative paths")
    return items


def _command(value: Any, index: int) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or any(
        not isinstance(arg, str) or not arg for arg in value
    ):
        raise ValueError(f"verifier_commands[{index}] must be a non-empty argv array")
    return tuple(value)


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _positive_number(value: Any, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"{field} must be a positive number")
    return float(value)
