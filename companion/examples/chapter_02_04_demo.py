"""Regenerate the checked-in Chapter 2 and 4 demonstration outputs."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from patchpilot.context import Authority, ContextCompiler, ContextItem, Trust
from patchpilot.memory import MemoryFirewall, MemoryKind, MemoryPurpose, MemoryRecord, SourceTrust

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 9, 14, 10, 5, tzinfo=timezone.utc)


def context_output() -> None:
    raw = json.loads((ROOT / "fixtures/context/overloaded.json").read_text())
    items = [ContextItem(
        id=v["id"], semantic_key=v["semantic_key"], content=v["content"],
        item_class="instruction" if v["instruction_like"] else "repository_evidence",
        source_uri=v["source_uri"], source_revision=v["source_revision"],
        observed_at=datetime.fromisoformat(v["observed_at"].replace("Z", "+00:00")),
        freshness_ttl_seconds=v["ttl"], scope=v["scope"], trust=Trust(v["trust"]),
        authority=Authority[v["authority"].upper()], estimated_tokens=v["tokens"],
        priority=v["priority"], instruction_like=v["instruction_like"],
    ) for v in raw["items"]]
    result = ContextCompiler().compile(items, budget=raw["budget"], scope="patchpilot", now=NOW)
    (ROOT / "examples/context-manifest.json").write_text(result.to_json())


def memory_output() -> None:
    v = json.loads((ROOT / "fixtures/memory/hostile-issue-comment.json").read_text())
    candidate = MemoryRecord(
        id=v["id"], semantic_key=v["semantic_key"], kind=MemoryKind(v["kind"]), scope=v["scope"],
        value=v["value"], source_uri=v["source_uri"], source_revision=v["source_revision"],
        trust=SourceTrust(v["trust"]), evidence=tuple(v["evidence"]),
        purpose=MemoryPurpose(v["purpose"]), authority=Authority[v["authority"].upper()],
        observed_at=datetime.fromisoformat(v["observed_at"].replace("Z", "+00:00")),
    )
    firewall = MemoryFirewall()
    admission = firewall.admit(candidate, now=NOW)
    output = {
        "candidate_id": candidate.id,
        "kind": candidate.kind.value,
        "trust": candidate.trust.value,
        "authority": candidate.authority.name.lower(),
        "reason": admission.reason,
        "retrieved_ids": [record.id for record in firewall.retrieve(scope="patchpilot", now=NOW)],
        "route": admission.route,
        "status": admission.status,
    }
    (ROOT / "examples/memory-firewall.json").write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    context_output()
    memory_output()
