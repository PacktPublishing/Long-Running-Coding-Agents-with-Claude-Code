#!/usr/bin/env python3
"""Protected local checks for declarative pagination candidates; no arbitrary code."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

VERSION = "1.0.0"
PACKAGE_VERSION = "2.0.0"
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
REQUIRED = ["alpha-page-exact", "stable-cursor", "unknown-tenant"]
REFERENCE = b'Tenant authorisation precedes selection. Use stable event_id cursors. Unknown tenants see no rows.\n'


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def validate(request):
    if not isinstance(request, dict) or set(request) != {"schema_version", "candidate", "required_test_ids"}:
        raise ValueError("invalid-input")
    if request["schema_version"] != VERSION:
        raise ValueError("unsupported-version")
    ids = request["required_test_ids"]
    if not isinstance(ids, list) or any(type(x) is not str for x in ids) or sorted(ids) != REQUIRED:
        raise ValueError("required-tests-mismatch")
    candidate = request["candidate"]
    if not isinstance(candidate, dict) or set(candidate) != {"mode"} or candidate["mode"] not in ("tenant-first", "slice-first", "unfiltered"):
        raise ValueError("invalid-candidate")
    return candidate


def check_reference(root):
    path = root / "references" / "pagination.txt"
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing-reference")
    if path.read_bytes() != REFERENCE:
        raise ValueError("reference-integrity")


def page(mode, tenant, after, size):
    rows = [(1, "alpha"), (2, "beta"), (3, "alpha"), (4, "beta"), (5, "alpha")]
    if mode == "tenant-first":
        authorised = [row for row in rows if row[1] == tenant]
        return [row for row in authorised if row[0] > after][:size]
    eligible = [row for row in rows if row[0] > after]
    if mode == "slice-first":
        # Filtering still protects tenants, but selection can short-fill a page.
        return [row for row in eligible[:size] if row[1] == tenant]
    if mode == "unfiltered":
        # Separate negative fixture: tenant authorization is absent.
        return eligible[:size]
    raise ValueError("invalid-candidate")


def worker(request):
    candidate = validate(request)
    mode = candidate["mode"]
    first = page(mode, "alpha", 0, 2)
    second = page(mode, "alpha", first[-1][0], 2)
    outcomes = {
        "alpha-page-exact": first == [(1, "alpha"), (3, "alpha")],
        "stable-cursor": second == [(5, "alpha")],
        "unknown-tenant": page(mode, "unknown", 0, 2) == [],
    }
    return {"candidate_sha256": hashlib.sha256(canonical(candidate)).hexdigest(), "tests": outcomes}


def verify(request, root=ROOT, timeout=2.0):
    candidate = validate(request)
    check_reference(root)
    digest = hashlib.sha256(canonical(candidate)).hexdigest()
    base = {"schema_version": VERSION, "package_version": PACKAGE_VERSION, "skill": "patchpilot-verify", "candidate_sha256": digest,
            "reference_sha256": hashlib.sha256(REFERENCE).hexdigest(), "accepted": False}
    try:
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker"],
                                input=canonical(request), capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return dict(base, status="blocked", reason="script-timeout")
    except OSError:
        return dict(base, status="blocked", reason="script-unavailable")
    if result.returncode != 0:
        return dict(base, status="blocked", reason="script-nonzero")
    try:
        report = decode_json(result.stdout)
        if not isinstance(report, dict) or set(report) != {"candidate_sha256", "tests"} or report["candidate_sha256"] != digest:
            raise ValueError("invalid-worker-report")
        tests = report["tests"]
        if not isinstance(tests, dict) or sorted(tests) != REQUIRED or any(type(v) is not bool for v in tests.values()):
            raise ValueError("invalid-worker-tests")
    except (ValueError, TypeError):
        return dict(base, status="blocked", reason="script-invalid-output")
    accepted = all(tests.values())
    return dict(base, status="accepted" if accepted else "rejected", accepted=accepted, tests=tests)


def main():
    try:
        if sys.argv[1:] == ["--worker"]:
            print(json.dumps(worker(decode_json(sys.stdin.buffer.read(MAX_JSON_BYTES + 1))), sort_keys=True))
            return 0
        if len(sys.argv) != 2:
            raise ValueError("input-path-required")
        result = verify(read_request(Path(sys.argv[1])))
    except (ValueError, OSError):
        print(json.dumps({"status": "blocked", "reason": "invalid-input-or-reference", "accepted": False}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
