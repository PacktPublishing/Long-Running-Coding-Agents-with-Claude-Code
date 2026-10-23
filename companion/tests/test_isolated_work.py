from pathlib import Path
import json
import subprocess
import sys
import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
sys.path.insert(0, str(EXAMPLES))
import chapter_13_demo as demo

FAULTS = {
    'scope': 'scope violation', 'symlink': 'unsafe candidate mode',
    'dirty': 'dirty checkout', 'stale': 'stale or future evidence',
    'mismatch': 'identity mismatch', 'tree': 'identity mismatch',
    'report': 'invalid report', 'report-digest': 'report candidate mismatch',
    'post-merge': 'dirty verifier', 'owner-moved': 'owner moved',
    'post-merge-committed': 'protected checks rejected',
}


def test_real_worktrees_and_integrated_verification():
    result = demo.run()
    assert result['status'] == 'accepted'
    assert result['worktrees_observed'] == 4
    assert result['post_merge_revalidated'] is True


@pytest.mark.parametrize('fault,reason', FAULTS.items())
def test_rejected_at_expected_gate(fault, reason):
    with pytest.raises(RuntimeError, match=reason):
        demo.run(fault)


@pytest.mark.parametrize('optimised', [False, True])
def test_demo_survives_optimisation(optimised):
    cmd = [sys.executable] + (['-O'] if optimised else []) + [str(EXAMPLES/'chapter_13_demo.py')]
    completed = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
    assert completed.returncode == 0, completed.stderr
    output = json.loads(completed.stdout)
    assert set(output['rejected']) == set(FAULTS)
    assert output['positive']['status'] == 'accepted'


@pytest.mark.parametrize('report', [None, [], 'accepted', 1])
def test_non_object_report_is_refused(report):
    receipt = dict(base='b', candidate='c', tree='t', issued=100, report=report)
    with pytest.raises(RuntimeError, match='report shape'):
        demo.reconcile(receipt, base='b', candidate='c', tree='t', now=100)


@pytest.mark.parametrize('optimised', [False, True])
@pytest.mark.parametrize('replacement,reason', [
    ("positive['status'] = 'rejected'", 'positive decision mismatch'),
    ("positive['post_merge_revalidated'] = False", 'positive verification missing'),
    ("positive['worktrees_observed'] = 3", 'workspace accounting mismatch'),
])
def test_positive_summary_mutation_is_not_hidden_by_optimisation(optimised, replacement, reason):
    # Run the real script body with a corrupted result immediately after its real positive run.
    path = EXAMPLES/'chapter_13_demo.py'
    source = path.read_text()
    needle = '    positive = run()\n'
    assert source.count(needle) == 1
    source = source.replace(needle, needle + '    ' + replacement + '\n')
    launcher = 'import sys;sys.path.insert(0,' + repr(str(EXAMPLES)) + ');exec(compile(' + repr(source) + ',' + repr(str(path)) + ",'exec'),{'__name__':'__main__','__file__':" + repr(str(path)) + '})'
    cmd = [sys.executable] + (['-O'] if optimised else []) + ['-c', launcher]
    completed = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
    assert completed.returncode != 0
    assert reason in completed.stderr
