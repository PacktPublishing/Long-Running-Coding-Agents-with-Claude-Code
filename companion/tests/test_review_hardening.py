from pathlib import Path
import sys

import pytest

from patchpilot.verifier import run_verifier


def test_zero_exit_without_required_junit_is_not_acceptance(tmp_path):
    receipt = run_verifier([sys.executable, "-c", "import os; os._exit(0)"], tmp_path, 2,
                           required_test_ids=("test_gate::test_required",))
    assert receipt.exit_code == 0
    assert receipt.status == "evidence_invalid"


@pytest.mark.parametrize("code", [124, 127])
def test_real_process_codes_are_not_controller_status(tmp_path, code):
    receipt = run_verifier([sys.executable, "-c", f"raise SystemExit({code})"], tmp_path, 2)
    assert receipt.exit_code == code
    assert receipt.status == "process_failed"


def test_junit_gate_runs_required_test(tmp_path):
    (tmp_path / "test_gate.py").write_text("def test_required(): assert True\n")
    receipt = run_verifier([sys.executable, "-m", "pytest", "-q", str(tmp_path / "test_gate.py")],
                           tmp_path, 10, required_test_ids=("test_gate::test_required",))
    assert receipt.status == "passed"
    assert receipt.junit["passed_ids"] == ["test_gate::test_required"]


@pytest.mark.parametrize("body", ["import pytest\ndef test_required(): pytest.skip('no')\n",
                                  "def test_other(): pass\n"])
def test_skipped_or_missing_required_test_fails(tmp_path, body):
    (tmp_path / "test_gate.py").write_text(body)
    receipt = run_verifier([sys.executable, "-m", "pytest", "-q", str(tmp_path / "test_gate.py")],
                           tmp_path, 10, required_test_ids=("test_gate::test_required",))
    assert receipt.status == "evidence_invalid"


def test_xml_rejects_duplicate_identity(tmp_path):
    from patchpilot.verifier import validate_junit
    p = tmp_path / "report.xml"
    p.write_text('<testsuite><testcase classname="test_gate" name="test_required"/>'
                 '<testcase classname="test_gate" name="test_required"/></testsuite>')
    assert not validate_junit(p, ("test_gate::test_required",))["valid"]


def test_state_aware_fingerprint_distinguishes_genuine_edit():
    from patchpilot.circuit import action_fingerprint
    action = {"tool": "test"}
    assert action_fingerprint(action, "tree-a") != action_fingerprint(action, "tree-b")


def test_external_receipts_reject_worktree_destination(tmp_path, monkeypatch):
    from patchpilot.cli import require_external_run_dir
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="outside"):
        require_external_run_dir(tmp_path / "receipts")
