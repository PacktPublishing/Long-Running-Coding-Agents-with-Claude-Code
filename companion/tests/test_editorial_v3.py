"""Regression evidence for the complete author feedback, September 2026."""
import importlib.util
from pathlib import Path

import pytest

from patchpilot.issue_adapter import DiscoveryAdapter
from patchpilot.retrieval import Retriever, digest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("v3_verify", ROOT / "skills/patchpilot-verify/scripts/verify.py")
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)


@pytest.mark.parametrize("denial", ["origin", "digest", "missing"])
def test_denied_seed_cannot_authorise_dependency(tmp_path, denial):
    (tmp_path / "seed").write_text("seed")
    (tmp_path / "dependency").write_text("dependency")
    entries = [dict(id=name, path=name, origin="repository", sha256=digest(name.encode()),
                    revision="fixture", dependencies=["dependency"] if name == "seed" else [])
               for name in ("seed", "dependency")]
    if denial == "origin":
        entries[0]["origin"] = "issue"
    elif denial == "digest":
        entries[0]["sha256"] = "0" * 64
    else:
        (tmp_path / "seed").unlink()
    result = Retriever(tmp_path, entries).run(seed=["seed"], required=["dependency"],
        query="dependency", budget=100, spill_root=tmp_path / "spill")
    assert result["decision"] == "blocked"
    assert result["plan"]["expansion_ids"] == []
    assert result["plan"]["read_attempts"] == ["seed"]


def test_revoked_capability_prevents_source_dispatch():
    class Source:
        calls = 0
        def read(self, issue_id, timeout):
            self.calls += 1
            return b'{"id":"PP-1","title":"Example","body":"body"}'
    source = Source()
    adapter = DiscoveryAdapter(source)
    adapter.capabilities = frozenset()
    assert adapter.call("read_issue", {"issue_id": "PP-1"}, idempotency_key="one").status == "capability_denied"
    assert source.calls == 0


def test_slice_first_shortfills_without_cross_tenant_rows():
    assert V.page("slice-first", "alpha", 0, 2) == [(1, "alpha")]
    assert V.page("slice-first", "unknown", 0, 2) == []
    request = {"schema_version": "1.0.0", "candidate": {"mode": "slice-first"}, "required_test_ids": V.REQUIRED}
    result = V.verify(request)
    assert result["status"] == "rejected"
    assert result["tests"] == {"alpha-page-exact": False, "stable-cursor": False, "unknown-tenant": True}


def test_unfiltered_remains_distinct_negative_fixture():
    request = {"schema_version": "1.0.0", "candidate": {"mode": "unfiltered"}, "required_test_ids": V.REQUIRED}
    result = V.verify(request)
    assert result["status"] == "rejected"
    assert not any(result["tests"].values())
    assert V.page("unfiltered", "alpha", 0, 2) == [(1, "alpha"), (2, "beta")]


def test_tenant_first_complete_page():
    assert V.page("tenant-first", "alpha", 0, 2) == [(1, "alpha"), (3, "alpha")]
    assert V.page("tenant-first", "alpha", 3, 2) == [(5, "alpha")]
