import pytest
from patchpilot.handbook_junit import required_tests_passed

CASE = '<testcase classname="test_gate" name="test_required">{}</testcase>'
REQUIRED = ('test_gate::test_required',)


@pytest.mark.parametrize('body,expected', [
    (CASE.format(''), True),
    ('', False),
    (CASE.format('<failure/>'), False),
    (CASE.format('<error/>'), False),
    (CASE.format('<skipped/>'), False),
    (CASE.format('') * 2, False),
    ('<testcase classname="test_gate" name="other"/>', False),
    ('<testcase name="test_required"/>', False),
])
def test_junit_handbook_traps(body, expected):
    assert required_tests_passed(f'<testsuite>{body}</testsuite>', REQUIRED) is expected


@pytest.mark.parametrize('xml,required', [
    ('malformed', REQUIRED), ('<other/>', REQUIRED),
    ('<testsuite/>', ()), ('<testsuite/>', REQUIRED * 2),
])
def test_invalid_report_or_contract(xml, required):
    assert not required_tests_passed(xml, required)
