from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from .contract import TaskContract
from .events import EventStore
from .policy import check_paths
from .replay import replay_actions
from .verifier import collect_provenance, run_verifier

OUTCOME_CODES = {"verified": 0, "verifier_failed": 1, "invalid_input": 2,
                 "policy_rejected": 3, "max_iterations": 4, "max_repeated_action": 5,
                 "timeout": 6, "launch_error": 7, "evidence_invalid": 8, "loop_timeout": 9}


def require_external_run_dir(run_dir: Path) -> None:
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    workspace = Path(root.stdout.strip()).resolve() if root.returncode == 0 else Path.cwd().resolve()
    if run_dir.resolve().is_relative_to(workspace):
        raise ValueError("run directory must be outside the worktree; same-UID isolation is not provided")


def claim_fresh_run_dir(run_dir: Path) -> None:
    """Reject reuse and atomically claim an empty external run directory.

    The exclusive marker arbitrates cooperating CLI processes, not hostile
    same-user writers. A failed run retains its marker and evidence.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    if any(run_dir.iterdir()):
        raise ValueError("run directory must be empty; choose a fresh directory")
    try:
        with (run_dir / ".patchpilot-run").open("x", encoding="utf-8") as marker:
            marker.write("claimed\n")
    except FileExistsError as error:
        raise ValueError("run directory already claimed; choose a fresh directory") from error


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="patchpilot")
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify", help="run the contract's verifier argv arrays")
    verify.add_argument("--contract", required=True, type=Path)
    verify.add_argument("--run-dir", required=True, type=Path)
    replay = commands.add_parser(
        "replay", help="replay inert JSONL actions through contract bounds"
    )
    replay.add_argument("--contract", required=True, type=Path)
    replay.add_argument("--actions", required=True, type=Path)
    replay.add_argument("--run-dir", required=True, type=Path)
    diff = commands.add_parser("check-diff", help="check changed paths against policy")
    diff.add_argument("--contract", required=True, type=Path)
    diff.add_argument("--base", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        contract = TaskContract.from_json(args.contract)
        if hasattr(args, "run_dir"):
            require_external_run_dir(args.run_dir)
            claim_fresh_run_dir(args.run_dir)
        if args.command == "verify":
            return _verify(contract, args.contract, args.run_dir)
        if args.command == "replay":
            result = replay_actions(contract, args.actions, args.run_dir)
            print(
                f"{result.status}: {result.stop_reason} "
                f"after {result.iterations} iteration(s)"
            )
            return 0 if result.status == "completed" else OUTCOME_CODES[result.stop_reason]
        return _check_diff(contract, args.base)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"patchpilot: {error}", file=sys.stderr)
        return 2


def _verify(contract: TaskContract, contract_path: Path, run_dir: Path) -> int:
    # Capture provenance before creating run artifacts, so they cannot describe themselves.
    provenance = collect_provenance(Path.cwd(), contract_path)
    store = EventStore(run_dir)
    receipts_dir = run_dir / "receipts"
    receipts_dir.mkdir(parents=True, exist_ok=True)
    store.append({"type": "contract_loaded", "objective": contract.objective})
    began = time.monotonic()
    receipts = []
    for index, command in enumerate(contract.verifier_commands, start=1):
        remaining = contract.max_elapsed_seconds - (time.monotonic() - began)
        if remaining <= 0:
            break
        receipt = run_verifier(command, Path.cwd(), min(remaining, contract.command_timeout_seconds),
                               provenance=provenance, required_test_ids=contract.required_test_ids)
        payload = receipt.as_dict()
        receipts.append(payload)
        receipt_path = receipts_dir / f"verifier-{index:02d}.json"
        receipt_path.write_text(
            json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        store.append({"type": "verifier_completed", "index": index, **payload})
        if receipt.status != "passed":
            break
    expected = len(contract.verifier_commands)
    passed = len(receipts) == expected and all(
        item["status"] == "passed" for item in receipts
    )
    outcome = "verified" if passed else (receipts[-1]["status"] if receipts else "loop_timeout")
    if outcome == "process_failed":
        outcome = "verifier_failed"
    if (not passed and outcome == "passed") or time.monotonic() - began >= contract.max_elapsed_seconds:
        passed = False
        outcome = "loop_timeout"
    state = {
        "status": outcome,
        "objective": contract.objective,
        "verifiers_completed": len(receipts),
        "verifiers_expected": expected,
        "receipt_sha256": [item["sha256"] for item in receipts],
        "provenance": provenance,
        "escalation_owner": contract.escalation_owner,
        "escalation_required": not passed,
        "model_spend_usd": None,
        "spend_accounting": "not_metered_by_verifier",
    }
    store.append({"type": "run_completed", **state})
    store.write_final_state(state)
    print(f"{state['status']}: {len(receipts)}/{expected} verifier(s) completed")
    return OUTCOME_CODES[outcome]


def _check_diff(contract: TaskContract, base: str) -> int:
    prefix_result = subprocess.run(
        ["git", "rev-parse", "--show-prefix"],
        capture_output=True, check=False, shell=False,
    )
    if prefix_result.returncode != 0:
        message = prefix_result.stderr.decode("utf-8", errors="replace").strip()
        print(f"patchpilot: git diff failed: {message}", file=sys.stderr)
        return 2
    prefix = prefix_result.stdout.decode("utf-8", errors="surrogateescape").strip()
    # Treat renames as deletion/addition so policy checks both endpoints.
    completed = subprocess.run(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, "--"],
        capture_output=True, check=False, shell=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        print(f"patchpilot: git diff failed: {message}", file=sys.stderr)
        return 2
    diff_root_paths = [
        part.decode("utf-8", errors="surrogateescape")
        for part in completed.stdout.split(b"\0") if part
    ]
    untracked = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z", "--", "."],
        capture_output=True, check=False, shell=False,
    )
    if untracked.returncode != 0:
        message = untracked.stderr.decode("utf-8", errors="replace").strip()
        print(f"patchpilot: git diff failed: {message}", file=sys.stderr)
        return 2
    paths = [
        path[len(prefix):]
        if prefix and path.startswith(prefix)
        else ("../" + path if prefix else path)
        for path in diff_root_paths
    ]
    # Unlike `git diff`, `git ls-files` reports paths relative to this cwd.
    paths.extend(
        part.decode("utf-8", errors="surrogateescape")
        for part in untracked.stdout.split(b"\0") if part
    )
    decisions = check_paths(contract, paths)
    rejected = [(path, decision) for path, decision in decisions if not decision.allowed]
    for path, decision in decisions:
        print(f"{'ALLOW' if decision.allowed else 'REJECT'} {path}: {decision.reason}")
    if rejected:
        print(f"rejected: {len(rejected)} path(s)")
        return OUTCOME_CODES["policy_rejected"]
    print(f"allowed: {len(decisions)} changed path(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
