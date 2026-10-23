"""Run from companion: uv run --frozen python examples/chapter_08_demo.py.

All operations and test results below are simulated. This is not a sandbox,
real verifier, PR client, or Claude runtime.
"""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from patchpilot.gates import Action, Gate


def main() -> None:
    candidate = sha256(b"demo candidate snapshot").hexdigest()
    gate = Gate({"fixtures/readme.txt": "local teaching fixture"},
                ("unit", "policy"), clock=lambda: 100.0)
    action = {"kind": "propose_pr", "candidate_digest": candidate,
              "path": "fixtures/readme.txt"}
    print("Simulation only; no shell, network, real tests, or PR creation.")
    print("unapproved:", json.dumps(asdict(gate.dispatch(action)), sort_keys=True))
    # The trusted host, NOT the candidate, grants this approval.
    gate.approve(Action.parse(action))
    print("approved:", json.dumps(asdict(gate.dispatch(action)), sort_keys=True))
    print("replay:", json.dumps(asdict(gate.dispatch(action)), sort_keys=True))
    print("unsupported completion:", json.dumps(asdict(gate.complete(candidate)), sort_keys=True))
    with TemporaryDirectory() as directory:
        receipt = Path(directory) / "receipt.json"
        # Stand-in for a trusted local verifier writing its own output.
        receipt.write_text(json.dumps({"candidate_digest": candidate, "issued_at": 100,
                                      "tests": [{"id": "unit", "status": "pass"},
                                                {"id": "policy", "status": "pass"}]}),
                           encoding="utf-8")
        gate.record_receipt(receipt, candidate_digest=candidate)
        print("completion:", json.dumps(asdict(gate.complete(candidate)), sort_keys=True))


if __name__ == "__main__":
    main()
