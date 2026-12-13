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


@pytest.mark.parametrize('how', ['commit', 'update-ref'])
def test_owner_ref_moved_during_verification_refuses_handoff(monkeypatch, how):
    # Advance the owner ref while the detached verifier checkout is being checked.
    original = demo.verify
    seen = {}

    def verify_while_owner_moves(root):
        if not seen:
            owner = root.parent / 'owner'
            seen['base'] = demo.git(owner, 'rev-parse', 'refs/heads/owner')
            if how == 'commit':
                demo.git(owner, 'commit', '--allow-empty', '-m', 'concurrent owner decision')
            else:
                moved = demo.git(owner, 'commit-tree', seen['base'] + '^{tree}', '-p', seen['base'],
                                 '-m', 'ref moved without touching the checkout')
                demo.git(owner, 'update-ref', 'refs/heads/owner', moved, seen['base'])
            seen['moved'] = demo.git(owner, 'rev-parse', 'refs/heads/owner')
            seen['verifier_head'] = demo.git(root, 'rev-parse', 'HEAD')
        report = original(root)
        seen['verified'] = True
        return report

    monkeypatch.setattr(demo, 'verify', verify_while_owner_moves)
    with pytest.raises(RuntimeError, match='owner moved'):
        demo.run()
    assert seen['verified'] is True
    assert seen['moved'] != seen['base']
    assert seen['verifier_head'] != seen['moved']


@pytest.mark.parametrize('how', ['commit', 'update-ref'])
def test_owner_ref_moved_during_final_integrated_verification_refuses_handoff(monkeypatch, how):
    original = demo.verify
    calls = []
    seen = {}

    def verify_while_owner_moves(root):
        calls.append(root.name)
        report = original(root)
        if root.name == 'integrated-verifier':
            owner = root.parent / 'owner'
            seen['candidate'] = demo.git(owner, 'rev-parse', 'refs/heads/owner')
            seen['verifier_head'] = demo.git(root, 'rev-parse', 'HEAD')
            if how == 'commit':
                demo.git(owner, 'commit', '--allow-empty', '-m', 'concurrent owner decision')
            else:
                moved = demo.git(owner, 'commit-tree', seen['candidate'] + '^{tree}',
                                 '-p', seen['candidate'], '-m', 'ref moved during final verification')
                demo.git(owner, 'update-ref', 'refs/heads/owner', moved, seen['candidate'])
            seen['moved'] = demo.git(owner, 'rev-parse', 'refs/heads/owner')
            seen['verified'] = report['accepted']
        return report

    monkeypatch.setattr(demo, 'verify', verify_while_owner_moves)
    with pytest.raises(RuntimeError, match='^owner moved$'):
        demo.run()
    assert calls == ['verifier', 'integrated-verifier']
    assert seen['verified'] is True
    assert seen['verifier_head'] == seen['candidate']
    assert seen['moved'] != seen['candidate']
