"""Real Git rename regressions for both endpoints of the path-policy gate."""
from __future__ import annotations

import json
import subprocess

import pytest

from patchpilot.cli import main


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.mark.parametrize("nested", [False, True], ids=["root", "nested"])
@pytest.mark.parametrize("committed", [False, True], ids=["staged", "committed"])
@pytest.mark.parametrize(
    "source,destination,allowed,protected,rejected",
    [
        ("protected.py", "allowed.py", ["protected.py", "allowed.py", "renamed.py"], ["protected.py"], "protected.py"),
        ("allowed.py", "protected.py", ["protected.py", "allowed.py", "renamed.py"], ["protected.py"], "protected.py"),
        ("outside.py", "allowed.py", ["allowed.py"], [], "outside.py"),
        ("allowed.py", "outside.py", ["allowed.py"], [], "outside.py"),
        ("allowed.py", "renamed.py", ["protected.py", "allowed.py", "renamed.py"], [], None),
    ],
    ids=["protected-source", "protected-destination", "outside-source",
         "outside-destination", "allowed-rename"],
)
def test_check_diff_checks_both_rename_endpoints(
    tmp_path, monkeypatch, capsys, nested, committed,
    source, destination, allowed, protected, rejected,
):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve()))
    repo = tmp_path / "repo"
    project = repo / "project" if nested else repo
    project.mkdir(parents=True)
    (project / source).write_text("unchanged content\n", encoding="utf-8")
    contract_path = tmp_path / "contract.json"
    contract_path.write_text(json.dumps({
        "objective": "check both rename endpoints",
        "allowed_paths": allowed,
        "protected_paths": protected,
        "verifier_commands": [["true"]],
        "max_iterations": 2,
        "max_elapsed_seconds": 5,
        "command_timeout_seconds": 1,
        "max_repeated_action": 2,
        "max_model_spend_usd": 0,
        "escalation_owner": "test-maintainer",
    }), encoding="utf-8")
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.test")
    git(repo, "config", "commit.gpgsign", "false")
    git(repo, "config", "diff.renames", "true")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "before rename")
    base = git(repo, "rev-parse", "HEAD").stdout.decode().strip()
    git(project, "mv", source, destination)
    if committed:
        git(repo, "commit", "-qm", "rename")
    prefix = "project/" if nested else ""
    # Prove this fixture reaches Git's rename compression, not deletion/addition.
    assert git(project, "diff", "--name-status", "-z", base, "--").stdout == (
        f"R100\0{prefix}{source}\0{prefix}{destination}\0".encode()
    )
    monkeypatch.chdir(project)
    result = main(["check-diff", "--contract", str(contract_path), "--base", base])
    output = capsys.readouterr().out
    assert result == (3 if rejected else 0), output
    for endpoint in (source, destination):
        decision = "REJECT" if endpoint == rejected else "ALLOW"
        assert f"{decision} {endpoint}:" in output
    assert ("rejected: 1 path(s)" if rejected else "allowed: 2 changed path(s)") in output
