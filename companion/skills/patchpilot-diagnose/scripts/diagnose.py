#!/usr/bin/env python3
"""Local diagnosis fixture, not a Claude selector or repository retriever."""
import hashlib
import json
from pathlib import Path
import sys

VERSION = "1.0.0"
MAX_JSON_BYTES = 65536


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate-json-key")
        result[key] = value
    return result


def decode_json(data):
    if len(data) > MAX_JSON_BYTES:
        raise ValueError("json-too-large")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid-json") from error


def read_request(path):
    with path.open("rb") as stream:
        return decode_json(stream.read(MAX_JSON_BYTES + 1))


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = b'Tenant authorisation precedes selection. Use stable event_id cursors. Unknown tenants see no rows.\n'


def select(intents):
    """Exact-tag routing is deliberately not natural-language classification."""
    if not isinstance(intents, list) or any(type(x) is not str for x in intents):
        raise ValueError("invalid-intents")
    hits = sorted(set(intents) & {"diagnose-pagination", "verify-pagination"})
    return {"status": "ambiguous" if len(hits) > 1 else "selected" if hits else "none",
            "skill": hits[0].replace("-pagination", "") if len(hits) == 1 else None}


def diagnose(request, root=ROOT):
    if not isinstance(request, dict) or set(request) != {"schema_version", "observed_test_ids"}:
        raise ValueError("invalid-input")
    if request["schema_version"] != VERSION:
        raise ValueError("unsupported-version")
    ids = request["observed_test_ids"]
    required = {"alpha-page-exact", "stable-cursor", "unknown-tenant"}
    if not isinstance(ids, list) or any(type(x) is not str for x in ids) or len(ids) != len(set(ids)) or not set(ids) <= required:
        raise ValueError("invalid-test-ids")
    path = root / "references" / "pagination.txt"
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing-reference")
    if path.read_bytes() != REFERENCE:
        raise ValueError("reference-integrity")
    missing = sorted(required - set(ids))
    return {"schema_version": VERSION, "skill": "patchpilot-diagnose", "status": "needs-evidence" if missing else "ready-for-verification",
            "missing_test_ids": missing, "authority": "advisory", "accepted": False,
            "reference_sha256": hashlib.sha256(REFERENCE).hexdigest()}


def main():
    try:
        if len(sys.argv) != 2:
            raise ValueError("input-path-required")
        result = diagnose(read_request(Path(sys.argv[1])))
    except (ValueError, OSError):
        print(json.dumps({"status": "blocked", "reason": "invalid-input-or-reference"}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
