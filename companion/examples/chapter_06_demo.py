"""Run from companion: PYTHONPATH=src python examples/chapter_06_demo.py."""
import json
from pathlib import Path

from patchpilot.issue_adapter import DiscoveryAdapter, LocalIssueSource


def main():
    root = Path(__file__).resolve().parents[1] / "fixtures" / "tools"
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    adapter = DiscoveryAdapter(LocalIssueSource(root))
    rows = []
    for issue_id in ("PP-1", "PP-2", "PP-3", "PP-4", "PP-999"):
        result = adapter.call("read_issue", {"issue_id": issue_id}, idempotency_key=issue_id)
        rows.append(result.receipt())
    rows.append(adapter.call("write_issue", {}, idempotency_key="denied").receipt())
    rows.append(adapter.call("read_issue", {"issue_id": "PP-1"}, idempotency_key="PP-1").receipt())
    rows.append(adapter.call("read_issue", {"issue_id": "PP-2"}, idempotency_key="PP-1").receipt())
    if [row["status"] for row in rows] != ["ok", "ok", "malformed", "malformed", "unavailable", "capability_denied", "ok", "idempotency_conflict"]:
        raise RuntimeError("unexpected adapter statuses")
    fixtures_unchanged = before == {p.name: p.read_bytes() for p in root.iterdir()}
    if not fixtures_unchanged:
        raise RuntimeError("fixtures changed")
    print(json.dumps({"evidence_scope": "local deterministic adapter; no live MCP, Claude or OS sandbox", "receipts": rows, "fixtures_unchanged": fixtures_unchanged}, indent=2))


if __name__ == "__main__":
    main()
