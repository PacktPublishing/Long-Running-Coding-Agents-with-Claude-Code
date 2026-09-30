"""Teaching parser for the handbook, not a security verifier.

Use patchpilot.verifier.validate_junit for file/structure/count validation and
run_verifier for process status, fresh output paths, deadlines and receipts.
"""
import xml.etree.ElementTree as ET
from collections.abc import Sequence


def required_tests_passed(xml: str, required_test_ids: Sequence[str]) -> bool:
    if not required_test_ids or len(set(required_test_ids)) != len(required_test_ids):
        return False
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return False
    if root.tag not in ('testsuite', 'testsuites'):
        return False
    cases = list(root.iter('testcase'))
    if not cases or any(not c.get('classname') or not c.get('name') for c in cases):
        return False
    ids = [f"{c.get('classname')}::{c.get('name')}" for c in cases]
    if len(ids) != len(set(ids)):
        return False
    if any(list(root.iter(tag)) for tag in ('failure', 'error', 'skipped')):
        return False
    return set(required_test_ids).issubset(ids)
