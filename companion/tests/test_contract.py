from __future__ import annotations

import json
from dataclasses import FrozenInstanceError

import pytest

from patchpilot.contract import TaskContract


def valid_contract() -> dict[str, object]:
    return {
        "objective": "keep the boundary",
        "allowed_paths": ["src", "tests/unit"],
        "protected_paths": ["src/secrets.py", "tests/acceptance"],
        "verifier_commands": [["python", "-c", "print('ok')"]],
        "max_iterations": 3,
        "max_elapsed_seconds": 10,
        "command_timeout_seconds": 1,
        "max_repeated_action": 2,
        "max_model_spend_usd": 0,
        "escalation_owner": "test-maintainer",
    }


def write_contract(tmp_path, overrides=None):
    value = valid_contract()
    value.update(overrides or {})
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_contract_loads_as_deeply_immutable_values(tmp_path) -> None:
    contract = TaskContract.from_json(write_contract(tmp_path))
    assert contract.verifier_commands == (("python", "-c", "print('ok')"),)
    with pytest.raises(FrozenInstanceError):
        contract.objective = "changed"  # type: ignore[misc]
    with pytest.raises(TypeError):
        contract.allowed_paths[0] = "elsewhere"  # type: ignore[index]


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"max_iterations": 0}, "max_iterations"),
        ({"max_repeated_action": True}, "max_repeated_action"),
        ({"allowed_paths": []}, "allowed_paths"),
        ({"verifier_commands": ["pytest"]}, "verifier_commands"),
        ({"objective": ""}, "objective"),
    ],
)
def test_contract_rejects_invalid_boundaries(tmp_path, overrides, message) -> None:
    with pytest.raises(ValueError, match=message):
        TaskContract.from_json(write_contract(tmp_path, overrides))


def test_contract_rejects_unknown_and_missing_fields(tmp_path) -> None:
    value = valid_contract()
    del value["objective"]
    value["surprise"] = 1
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="missing fields: objective; unknown fields: surprise"):
        TaskContract.from_json(path)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_contract_rejects_non_finite_json_numbers(tmp_path, constant) -> None:
    text = json.dumps(valid_contract()).replace(
        '"max_elapsed_seconds": 10', f'"max_elapsed_seconds": {constant}'
    )
    path = tmp_path / "contract.json"
    path.write_text(text)
    with pytest.raises(ValueError, match="non-finite JSON number"):
        TaskContract.from_json(path)


@pytest.mark.parametrize(
    "rule",
    ["/absolute", "secret/../secret", "tests\\acceptance", "src/./module", "src/"],
)
def test_contract_rejects_malformed_path_rules(tmp_path, rule) -> None:
    with pytest.raises(ValueError, match="normalized repository-relative paths"):
        TaskContract.from_json(write_contract(tmp_path, {"protected_paths": [rule]}))
