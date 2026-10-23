"""Reviewer regression checks for the JSON timing contract."""
import json
from pathlib import Path
import pytest
from patchpilot.contract import TaskContract
from patchpilot.policy import check_path


@pytest.mark.parametrize("timeout", [30, 31])
def test_command_timeout_must_leave_run_budget(tmp_path, timeout):
    raw = json.loads(Path("examples/pagination-contract.json").read_text())
    raw["command_timeout_seconds"] = timeout
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="must be less"):
        TaskContract.from_json(path)


def test_published_contract_has_protected_model_and_cursor_mutations():
    contract = TaskContract.from_json("examples/pagination-contract.json")
    assert not check_path(contract, "fixtures/pagination/models.py").allowed
    assert check_path(contract, "fixtures/pagination/pagination.py").allowed
    assert len(contract.required_test_ids) == 4
    assert contract.command_timeout_seconds < contract.max_elapsed_seconds
