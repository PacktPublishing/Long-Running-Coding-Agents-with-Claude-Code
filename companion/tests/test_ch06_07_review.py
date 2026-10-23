"""Reviewer lessons: typed dispatch and the unauthenticated worker boundary."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from patchpilot.issue_adapter import DiscoveryAdapter

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("operation", [[], {}, None, 1, True, ["read_issue"]])
def test_non_string_operation_is_denied_before_source_access(operation):
    class NeverRead:
        def read(self, issue_id, timeout):
            pytest.fail("invalid dispatch reached source")
    result = DiscoveryAdapter(NeverRead()).call(
        operation, {"issue_id": "PP-1"}, idempotency_key="review"
    )
    assert result.status == "capability_denied"
    assert result.attempts == 0
    assert result.evidence is None


def test_matching_digest_forgery_is_a_documented_false_acceptance(monkeypatch):
    """A hash binds candidate bytes; it does not authenticate test execution."""
    path = ROOT / "skills/patchpilot-verify/scripts/verify.py"
    spec = importlib.util.spec_from_file_location("review_verify", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    request = json.loads((ROOT / "skills/patchpilot-verify/fixtures/unfiltered.json").read_text())
    honest = module.verify(request)
    assert honest["accepted"] is False
    assert honest["tests"]["unknown-tenant"] is False
    digest = hashlib.sha256(module.canonical(request["candidate"])).hexdigest()
    forged = {"candidate_sha256": digest, "tests": {name: True for name in module.REQUIRED}}
    monkeypatch.setattr(module.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
        returncode=0, stdout=json.dumps(forged).encode(), stderr=b""))
    result = module.verify(request)
    assert result["status"] == "accepted"
    assert result["accepted"] is True
    # This expected false acceptance records the trusted-worker assumption;
    # it is not a security fix or evidence of authenticated execution.
