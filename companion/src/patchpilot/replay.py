from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .circuit import RepeatedActionCircuitBreaker, action_fingerprint
from .contract import TaskContract
from .events import EventStore


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    stop_reason: str
    iterations: int


def replay_actions(contract: TaskContract, actions_path: Path, run_dir: Path) -> ReplayResult:
    """Replay inert JSON actions through both bounds; never execute them."""
    began = time.monotonic()
    actions = _load_actions(actions_path)
    store = EventStore(run_dir)
    breaker = RepeatedActionCircuitBreaker(contract.max_repeated_action)
    iterations = 0
    stop_reason = "actions_exhausted"

    for action in actions:
        if time.monotonic() - began >= contract.max_elapsed_seconds:
            stop_reason = "loop_timeout"
            break
        if iterations >= contract.max_iterations:
            stop_reason = "max_iterations"
            break
        iterations += 1
        fingerprint = action_fingerprint(action)
        repeated = breaker.record(action)
        store.append({
            "type": "action_replayed",
            "iteration": iterations,
            "fingerprint": fingerprint,
            "repeat_count": breaker.count(action),
        })
        if repeated:
            stop_reason = "max_repeated_action"
            break

    # Loading an empty trace or the final action can consume the remaining
    # budget. Deadline wins over exhaustion and other terminal decisions.
    if time.monotonic() - began >= contract.max_elapsed_seconds:
        stop_reason = "loop_timeout"
    stopped = stop_reason != "actions_exhausted"
    result = ReplayResult("stopped" if stopped else "completed", stop_reason, iterations)
    state = {
        "status": result.status,
        "stop_reason": result.stop_reason,
        "iterations": result.iterations,
        "max_iterations": contract.max_iterations,
        "max_repeated_action": contract.max_repeated_action,
        "escalation_owner": contract.escalation_owner,
        "escalation_required": stopped,
        "model_spend_usd": None,
        "spend_accounting": "not_applicable_inert_replay",
    }
    store.append({"type": "replay_completed", **state})
    store.write_final_state(state)
    return result


def _load_actions(path: Path) -> list[Mapping[str, Any]]:
    actions: list[Mapping[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line, parse_constant=_reject_constant)
        except (json.JSONDecodeError, ValueError) as error:
            raise ValueError(f"invalid action JSON on line {line_number}: {error}") from error
        if not isinstance(value, dict):
            raise ValueError(f"action on line {line_number} must be a JSON object")
        actions.append(value)
    return actions


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number is not allowed: {value}")
