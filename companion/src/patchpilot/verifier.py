from __future__ import annotations

import hashlib
import json
import os
import platform
import stat
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence


@dataclass(frozen=True, slots=True)
class VerificationReceipt:
    argv: tuple[str, ...]
    cwd: str
    started_at: str
    ended_at: str
    stdout: str
    stderr: str
    exit_code: int | None
    status: str
    junit: dict[str, object]
    provenance: dict[str, object]
    sha256: str

    def as_dict(self) -> dict[str, object]:
        value = asdict(self)
        value["argv"] = list(self.argv)
        return value


def run_verifier(
    argv: Sequence[str], cwd: str | Path, timeout: float,
    *, provenance: dict[str, object] | None = None,
    required_test_ids: Sequence[str] = (),
) -> VerificationReceipt:
    """Run a trusted argv. JUnit checks evidence completeness, not hostile-code isolation."""
    if not argv or any(not isinstance(arg, str) or not arg for arg in argv):
        raise ValueError("argv must contain non-empty strings")
    resolved_cwd = str(Path(cwd).resolve())
    started = _now()
    command = list(argv)
    # Fresh controller-created directory prevents accidental reuse of an old report.
    # A same-UID process can still forge XML; this is explicitly not an OS sandbox.
    with tempfile.TemporaryDirectory(prefix="patchpilot-junit-") as temporary:
        report = Path(temporary) / "results.xml"
        if required_test_ids:
            if any(arg.startswith("--junit") for arg in command):
                raise ValueError("controller owns the JUnit report path")
            command += [f"--junitxml={report}", "-o", "junit_family=xunit2"]
        try:
            completed = subprocess.run(
                command, cwd=resolved_cwd, capture_output=True, text=False,
                timeout=timeout, check=False, shell=False,
            )
            stdout = _text(completed.stdout)
            stderr = _text(completed.stderr)
            exit_code = completed.returncode
            status = "passed" if exit_code == 0 else "process_failed"
        except subprocess.TimeoutExpired as error:
            stdout = _text(error.stdout)
            stderr = _text(error.stderr) + f"verifier timed out after {timeout:g} seconds\n"
            exit_code = None
            status = "timeout"
        except OSError as error:
            stdout = ""
            stderr = f"could not start verifier: {error}\n"
            exit_code = None
            status = "launch_error"
        junit = validate_junit(report, required_test_ids) if required_test_ids else {
            "required": False, "valid": None, "reason": "process-only check"
        }
        if required_test_ids and status == "passed" and not junit["valid"]:
            status = "evidence_invalid"
    payload = {
        "argv": command, "cwd": resolved_cwd, "started_at": started,
        "ended_at": _now(), "stdout": stdout, "stderr": stderr,
        "exit_code": exit_code, "status": status, "junit": junit,
        "provenance": provenance or {},
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return VerificationReceipt(**{**payload, "argv": tuple(command), "sha256": digest})


def validate_junit(path: Path, required: Sequence[str]) -> dict[str, object]:
    """Require each declared classname::name exactly once and reject any skip/error/failure."""
    result: dict[str, object] = {"required": True, "valid": False, "passed_ids": []}
    if not required or len(set(required)) != len(required):
        return {**result, "reason": "required IDs must be nonempty and unique"}
    try:
        if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size > 5_000_000:
            raise ValueError("unsafe or oversized report")
        xml = path.read_text(encoding="utf-8")
        if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
            raise ValueError("DTD/entity declarations are forbidden")
        root = ET.fromstring(xml)
        if root.tag not in ("testsuite", "testsuites"):
            raise ValueError("unexpected JUnit root")
        allowed_children = {
            "testsuites": {"testsuite"},
            "testsuite": {"testcase", "properties", "system-out", "system-err"},
            "testcase": {"properties", "system-out", "system-err", "skipped", "failure", "error"},
            "properties": {"property"},
        }
        for node in root.iter():
            if any(child.tag not in allowed_children.get(node.tag, set()) for child in node):
                raise ValueError("invalid JUnit structure")
            if node.tag in ("testsuite", "testsuites"):
                for field, expected in (("tests", len(list(node.iter("testcase")))),
                                        ("failures", 0), ("errors", 0), ("skipped", 0)):
                    if field in node.attrib and (not node.attrib[field].isdigit()
                                                or int(node.attrib[field]) != expected):
                        raise ValueError(f"inconsistent JUnit {field} count")
        cases = list(root.iter("testcase"))
        if any(not case.get("classname") or not case.get("name") for case in cases):
            raise ValueError("missing test identity")
        ids = [f"{case.get('classname', '')}::{case.get('name', '')}" for case in cases]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate test identity")
        if any(list(root.iter(tag)) for tag in ("skipped", "failure", "error")):
            raise ValueError("report contains skip, failure, or error")
        if not set(required).issubset(ids):
            raise ValueError("required tests missing")
        result.update(valid=True, passed_ids=ids, reason="required tests passed", xml=xml,
                      report_sha256=hashlib.sha256(xml.encode()).hexdigest())
    except (OSError, ValueError, ET.ParseError) as error:
        result["reason"] = str(error)
    return result


def collect_provenance(cwd: Path, contract_path: Path) -> dict[str, object]:
    """Capture source/input identity for a verifier invocation."""
    cwd = cwd.resolve()
    contract_path = contract_path.resolve()
    lock_path = cwd / "uv.lock"
    head = _git(cwd, "rev-parse", "HEAD")
    tree = _git(cwd, "rev-parse", "HEAD^{tree}")
    status = _git_bytes(
        cwd, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", "."
    )
    diff = _git_bytes(cwd, "diff", "--binary", "HEAD", "--", ".")
    untracked_names = _git_bytes(
        cwd, "ls-files", "--others", "--exclude-standard", "-z", "--", "."
    )
    dirty_material = bytearray(status or b"")
    dirty_material.extend(diff or b"")
    if untracked_names is not None:
        for raw_name in sorted(name for name in untracked_names.split(b"\0") if name):
            dirty_material.extend(b"\0path\0" + raw_name + b"\0content\0")
            path = cwd / raw_name.decode("utf-8", errors="surrogateescape")
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                target = os.readlink(path).encode("utf-8", errors="surrogateescape")
                dirty_material.extend(b"symlink\0" + target)
            elif stat.S_ISREG(mode):
                dirty_material.extend(path.read_bytes())
    return {
        "git_head": head,
        "git_tree": tree,
        "git_dirty": bool(status),
        "dirty_state_sha256": (
            hashlib.sha256(dirty_material).hexdigest() if status is not None else None
        ),
        "contract_sha256": _file_digest(contract_path),
        "dependency_lock": "uv.lock" if lock_path.is_file() else None,
        "dependency_lock_sha256": _file_digest(lock_path) if lock_path.is_file() else None,
        "python_version": platform.python_version(),
    }


def _file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(cwd: Path, *args: str) -> str | None:
    value = _git_bytes(cwd, *args)
    return value.decode("utf-8", errors="replace").strip() if value is not None else None


def _git_bytes(cwd: Path, *args: str) -> bytes | None:
    completed = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, check=False, shell=False
    )
    return completed.stdout if completed.returncode == 0 else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", errors="backslashreplace") if isinstance(value, bytes) else value
