from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from patchpilot.cli import main


def contract(command, *, allowed=None, protected=None):
    return {
        "objective": "exercise the CLI",
        "allowed_paths": allowed or ["src"],
        "protected_paths": protected or [],
        "verifier_commands": [command],
        "max_iterations": 2,
        "max_elapsed_seconds": 5,
        "command_timeout_seconds": 1,
        "max_repeated_action": 2,
        "max_model_spend_usd": 0,
        "escalation_owner": "test-maintainer",
    }


@pytest.mark.parametrize("git_initialized", [False, True], ids=["source-only", "git-unborn"])
def test_verify_cli_writes_receipt_events_and_final_state(
    tmp_path, capsys, monkeypatch, git_initialized
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    lock_bytes = (Path(__file__).resolve().parents[1] / "uv.lock").read_bytes()
    (work / "uv.lock").write_bytes(lock_bytes)
    # Own the provenance context; never depend on the invoking checkout's Git state.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve()))
    monkeypatch.chdir(work)
    expected_dirty = None
    if git_initialized:
        _git(work, "init", "-q")  # No identity, commit, remote, or real-repository mutation.
        status = _git(work, "status", "--porcelain=v1", "-z",
                      "--untracked-files=all", "--", ".").stdout
        assert status == b"?? uv.lock\0"
        expected_dirty = hashlib.sha256(
            status + b"\0path\0uv.lock\0content\0" + lock_bytes
        ).hexdigest()
    else:
        assert subprocess.run(["git", "rev-parse", "--show-toplevel"],
                              capture_output=True).returncode != 0
    contract_path = tmp_path / "contract.json"
    contract_path.write_text(json.dumps(contract([sys.executable, "-c", "print('green')"])))
    run_dir = tmp_path / "run"

    assert main(["verify", "--contract", str(contract_path), "--run-dir", str(run_dir)]) == 0
    assert capsys.readouterr().out == "verified: 1/1 verifier(s) completed\n"
    final = json.loads((run_dir / "final-state.json").read_text())
    assert final["status"] == "verified"
    receipt = json.loads((run_dir / "receipts/verifier-01.json").read_text())
    assert receipt["stdout"] == "green\n"
    provenance = receipt["provenance"]
    assert provenance["contract_sha256"]
    assert provenance["dependency_lock"] == "uv.lock"
    assert provenance["dependency_lock_sha256"] == hashlib.sha256(lock_bytes).hexdigest()
    assert provenance["dirty_state_sha256"] == expected_dirty
    # Neither a source distribution nor an unborn Git tree has a committed identity.
    assert provenance["git_head"] is None
    assert provenance["git_tree"] is None
    assert provenance["git_dirty"] is git_initialized
    assert provenance["python_version"] == sys.version.split()[0]
    assert len((run_dir / "events.jsonl").read_text().splitlines()) == 3


def test_verify_cli_stops_after_failed_verifier(tmp_path) -> None:
    value = contract([sys.executable, "-c", "raise SystemExit(4)"])
    value["verifier_commands"].append([sys.executable, "-c", "print('not run')"])
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(value))
    run_dir = tmp_path / "run"
    assert main(["verify", "--contract", str(path), "--run-dir", str(run_dir)]) == 1
    state = json.loads((run_dir / "final-state.json").read_text())
    assert state["status"] == "verifier_failed"
    assert state["verifiers_completed"] == 1
    assert not (run_dir / "receipts/verifier-02.json").exists()


def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _repo_with_contract(tmp_path, protected=None):
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src/a.py").write_text("before\n")
    path = repo / "contract.json"
    path.write_text(json.dumps(contract(["true"], protected=protected)))
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "reader@example.test")
    _git(repo, "config", "user.name", "Reader")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "initial")
    return repo, path


def test_check_diff_accepts_allowed_changed_path(tmp_path, monkeypatch, capsys) -> None:
    repo, path = _repo_with_contract(tmp_path)
    (repo / "src/a.py").write_text("after\n")
    monkeypatch.chdir(repo)
    assert main(["check-diff", "--contract", str(path), "--base", "HEAD"]) == 0
    assert "ALLOW src/a.py" in capsys.readouterr().out


def test_check_diff_includes_untracked_paths(tmp_path, monkeypatch, capsys) -> None:
    repo, path = _repo_with_contract(tmp_path)
    (repo / "outside.txt").write_text("new\n")
    monkeypatch.chdir(repo)
    assert main(["check-diff", "--contract", str(path), "--base", "HEAD"]) == 3
    assert "REJECT outside.txt: outside allowed paths" in capsys.readouterr().out


def test_check_diff_accepts_allowed_untracked_path(tmp_path, monkeypatch, capsys) -> None:
    repo, path = _repo_with_contract(tmp_path)
    (repo / "src/new.py").write_text("new\n")
    monkeypatch.chdir(repo)
    assert main(["check-diff", "--contract", str(path), "--base", "HEAD"]) == 0
    assert "ALLOW src/new.py: allowed path" in capsys.readouterr().out


def test_check_diff_uses_the_working_directory_as_contract_root(tmp_path, monkeypatch, capsys) -> None:
    repo, path = _repo_with_contract(tmp_path, protected=["src/never.py"])
    project = repo / "project"
    (project / "src").mkdir(parents=True)
    (project / "src/a.py").write_text("before\n")
    path.rename(project / "contract.json")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "nested project")
    (project / "src/a.py").write_text("after\n")
    monkeypatch.chdir(project)
    assert main(["check-diff", "--contract", "contract.json", "--base", "HEAD"]) == 0
    assert "ALLOW src/a.py" in capsys.readouterr().out


def test_check_diff_rejects_protected_changed_path(tmp_path, monkeypatch, capsys) -> None:
    repo, path = _repo_with_contract(tmp_path, protected=["src/a.py"])
    (repo / "src/a.py").write_text("after\n")
    monkeypatch.chdir(repo)
    assert main(["check-diff", "--contract", str(path), "--base", "HEAD"]) == 3
    assert "REJECT src/a.py: protected path" in capsys.readouterr().out


def test_check_diff_reports_bad_git_ref(tmp_path, monkeypatch, capsys) -> None:
    repo, path = _repo_with_contract(tmp_path)
    monkeypatch.chdir(repo)
    assert main(["check-diff", "--contract", str(path), "--base", "missing-ref"]) == 2
    assert "git diff failed" in capsys.readouterr().err


def test_replay_cli_enforces_iteration_limit(tmp_path, capsys) -> None:
    value = contract(["true"])
    value["max_iterations"] = 2
    value["max_repeated_action"] = 3
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(value))
    actions = tmp_path / "actions.jsonl"
    actions.write_text('{"n":1}\n{"n":2}\n{"n":3}\n')
    run_dir = tmp_path / "run"

    assert main(["replay", "--contract", str(path), "--actions", str(actions),
                 "--run-dir", str(run_dir)]) == 4
    assert capsys.readouterr().out == "stopped: max_iterations after 2 iteration(s)\n"
    assert json.loads((run_dir / "final-state.json").read_text())["iterations"] == 2


def test_replay_cli_wires_repeated_action_breaker(tmp_path, capsys) -> None:
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(contract(["true"])))
    actions = tmp_path / "actions.jsonl"
    actions.write_text('{"tool":"edit","path":"a"}\n{"path":"a","tool":"edit"}\n')

    assert main(["replay", "--contract", str(path), "--actions", str(actions),
                 "--run-dir", str(tmp_path / "run")]) == 5
    assert capsys.readouterr().out == (
        "stopped: max_repeated_action after 2 iteration(s)\n"
    )


def test_replay_cli_completes_short_trace_and_rejects_nan(tmp_path, capsys) -> None:
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(contract(["true"])))
    actions = tmp_path / "actions.jsonl"
    actions.write_text('{"n":1}\n')
    assert main(["replay", "--contract", str(path), "--actions", str(actions),
                 "--run-dir", str(tmp_path / "ok")]) == 0
    assert "completed: actions_exhausted" in capsys.readouterr().out

    actions.write_text('{"n":NaN}\n')
    assert main(["replay", "--contract", str(path), "--actions", str(actions),
                 "--run-dir", str(tmp_path / "bad")]) == 2
    assert "non-finite JSON number" in capsys.readouterr().err
