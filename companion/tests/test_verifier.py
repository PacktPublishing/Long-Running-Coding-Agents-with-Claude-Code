from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime

from patchpilot.verifier import collect_provenance, run_verifier


def test_verifier_captures_process_and_verifiable_receipt(tmp_path) -> None:
    command = [
        sys.executable, "-c",
        "import os,sys; print(os.getcwd()); print('problem', file=sys.stderr); raise SystemExit(7)",
    ]
    receipt = run_verifier(command, tmp_path, timeout=5)
    assert receipt.argv == tuple(command)
    assert receipt.cwd == str(tmp_path.resolve())
    assert receipt.stdout.strip() == str(tmp_path.resolve())
    assert receipt.stderr == "problem\n"
    assert receipt.exit_code == 7
    assert datetime.fromisoformat(receipt.started_at) <= datetime.fromisoformat(receipt.ended_at)
    payload = receipt.as_dict()
    digest = payload.pop("sha256")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    assert digest == hashlib.sha256(canonical).hexdigest()


def test_verifier_passes_an_argv_without_shell_interpretation(tmp_path) -> None:
    marker = tmp_path / "must-not-exist"
    receipt = run_verifier(
        [sys.executable, "-c", "import sys; print(sys.argv[1])", f"; touch {marker}"],
        tmp_path,
        timeout=5,
    )
    assert receipt.exit_code == 0
    assert receipt.stdout.strip() == f"; touch {marker}"
    assert not marker.exists()


def test_verifier_turns_timeout_into_a_receipt(tmp_path) -> None:
    receipt = run_verifier([sys.executable, "-c", "import time; time.sleep(2)"], tmp_path, timeout=0.05)
    assert receipt.exit_code is None
    assert receipt.status == "timeout"
    assert "timed out" in receipt.stderr
    assert len(receipt.sha256) == 64


def test_verifier_turns_launch_failure_into_a_receipt(tmp_path) -> None:
    receipt = run_verifier(["patchpilot-command-that-does-not-exist"], tmp_path, timeout=1)
    assert receipt.exit_code is None
    assert receipt.status == "launch_error"
    assert "could not start verifier" in receipt.stderr
    assert len(receipt.sha256) == 64


def test_verifier_records_non_utf8_output_instead_of_aborting(tmp_path) -> None:
    receipt = run_verifier(
        [sys.executable, "-c", "import sys; sys.stdout.buffer.write(bytes([255]))"],
        tmp_path,
        timeout=5,
    )
    assert receipt.exit_code == 0
    assert receipt.stdout == r"\xff"
    assert len(receipt.sha256) == 64


def test_provenance_hashes_symlink_identity_without_following_target(tmp_path) -> None:
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "PatchPilot Test"], cwd=tmp_path, check=True)
    contract = tmp_path / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    subprocess.run(["git", "add", "contract.json"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "fixture"], cwd=tmp_path, check=True)

    outside_a = tmp_path.parent / f"{tmp_path.name}-outside-a"
    outside_b = tmp_path.parent / f"{tmp_path.name}-outside-b"
    outside_a.write_text("same", encoding="utf-8")
    outside_b.write_text("same", encoding="utf-8")
    link = tmp_path / "untracked-link"
    try:
        link.symlink_to(outside_a)
        digest_a = collect_provenance(tmp_path, contract)["dirty_state_sha256"]
        link.unlink()
        link.symlink_to(outside_b)
        digest_b = collect_provenance(tmp_path, contract)["dirty_state_sha256"]
        assert digest_a != digest_b

        outside_b.write_text("changed outside repository", encoding="utf-8")
        assert collect_provenance(tmp_path, contract)["dirty_state_sha256"] == digest_b
    finally:
        outside_a.unlink(missing_ok=True)
        outside_b.unlink(missing_ok=True)
