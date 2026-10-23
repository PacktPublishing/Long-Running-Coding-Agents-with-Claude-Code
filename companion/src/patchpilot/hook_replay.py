"""Offline comparison through inert targets only; never an unsafe executor."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from patchpilot.hook_adapter import Controller, canonical, parse


def compare(recorded: str) -> dict:
    # Intentionally weak: accepts the recorded proposal without policy. The only
    # target appends a constant; it cannot read a file or execute the command.
    proposal = parse(recorded)
    weak_calls = []
    if proposal.get("hook_event_name") == "PreToolUse":
        weak_calls.append("FAKE unsafe operation admitted; no external effect")
    gated = Controller()
    reply = gated.handle(recorded)
    return {"weak_fake_dispatches": len(weak_calls),
            "gated_fake_dispatches": len(gated.calls), "gated_rule": reply.record["rule"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    lines = args.fixture.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise ValueError("empty replay")
    controller = Controller()
    records = [controller.handle(line).record for line in lines]
    result = {"scope": "synthetic recorded adapter replay; no Claude, shell, network or sandbox",
              "comparison": compare(lines[0]), "fake_dispatches": len(controller.calls),
              "rules": [record["rule"] for record in records]}
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "events.jsonl").write_text("".join(canonical(r) + "\n" for r in records))
    (args.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(canonical(result))


if __name__ == "__main__":
    main()
