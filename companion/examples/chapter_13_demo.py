"""Real disposable Git worktrees; deterministic offline workers, not live agents.
Trusted sequential orchestration only. Shared UID/Git metadata are not containment.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

VERIFY = Path(__file__).resolve().parents[1] / 'skills/patchpilot-verify/scripts/verify.py'
CHECKS = runpy.run_path(str(VERIFY))


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.check_output(['git', '-c', 'core.hooksPath=/dev/null',
                                   '-c', 'commit.gpgsign=false', *args],
                                  cwd=root, env=env, stderr=subprocess.PIPE,
                                  timeout=35).decode().strip()


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def scope(root, base, candidate):
    require(not git(root, 'status', '--porcelain', '--untracked-files=all'), 'dirty checkout')
    require(git(root, 'diff', '--name-only', base, candidate) == 'candidate.json', 'scope violation')
    require(git(root, 'ls-tree', candidate, 'candidate.json').startswith('100644 blob '), 'unsafe candidate mode')


def verify(root):
    require(not git(root, 'status', '--porcelain', '--untracked-files=all'), 'dirty verifier')
    candidate = json.loads((root / 'candidate.json').read_text())
    report = CHECKS['verify']({'schema_version': '1.0.0', 'candidate': candidate,
                              'required_test_ids': CHECKS['REQUIRED']})
    require(report['accepted'] is True, 'protected checks rejected')
    return report


def reconcile(receipt, *, base, candidate, tree, now):
    require(type(receipt) is dict and set(receipt) == {'base', 'candidate', 'tree', 'issued', 'report'}, 'receipt shape')
    require((receipt['base'], receipt['candidate'], receipt['tree']) == (base, candidate, tree), 'identity mismatch')
    issued = receipt['issued']
    require(type(issued) in (int, float) and now - 60 < issued <= now, 'stale or future evidence')
    # This is a trusted in-process report, not worker-supplied authenticated evidence.
    from chapter_10_demo import decision
    report = receipt['report']
    require(type(report) is dict, 'report shape')
    require(decision([report], report.get('candidate_sha256')) == 'accepted', 'invalid report')


def run(fault=None):
    with tempfile.TemporaryDirectory(prefix='patchpilot-isolated-') as directory:
        top = Path(directory)
        owner = top / 'owner'; owner.mkdir()
        git(owner, 'init', '-b', 'owner')
        git(owner, 'config', 'user.name', 'Offline fixture')
        git(owner, 'config', 'user.email', 'fixture@example.invalid')
        (owner / 'candidate.json').write_text('{"mode":"slice-first"}\n')
        (owner / 'README').write_text('Disposable teaching repository.\n')
        git(owner, 'add', 'candidate.json', 'README'); git(owner, 'commit', '-m', 'baseline')
        base = git(owner, 'rev-parse', 'HEAD')
        implementer = top / 'implementer'
        git(owner, 'worktree', 'add', '-b', 'implementer', str(implementer), base)
        (implementer / 'candidate.json').write_text('{"mode":"tenant-first"}\n')
        if fault == 'scope':
            (implementer / 'README').write_text('unapproved edit\n')
        if fault == 'symlink':
            (implementer / 'candidate.json').unlink()
            (implementer / 'candidate.json').symlink_to('README')
        git(implementer, 'add', 'candidate.json', 'README'); git(implementer, 'commit', '-m', 'candidate')
        candidate = git(implementer, 'rev-parse', 'HEAD')
        if fault == 'dirty':
            (implementer / 'extra').write_text('untracked\n')
        scope(implementer, base, candidate)
        tree = git(implementer, 'rev-parse', 'HEAD^{tree}')
        verifier = top / 'verifier'
        git(owner, 'worktree', 'add', '--detach', str(verifier), candidate)
        report = verify(verifier)
        expected_digest = hashlib.sha256(CHECKS['canonical'](json.loads((verifier/'candidate.json').read_text()))).hexdigest()
        require(report['candidate_sha256'] == expected_digest, 'report candidate mismatch')
        receipt = dict(base=base, candidate=candidate, tree=tree, issued=100, report=report)
        if fault == 'stale': receipt['issued'] = 40
        if fault == 'mismatch': receipt['candidate'] = base
        if fault == 'tree': receipt['tree'] = '0' * 40
        if fault == 'report': receipt['report'] = {**report, 'accepted': False}
        if fault == 'report-digest': receipt['report'] = {**report, 'candidate_sha256': '0'*64}
        require(receipt['report']['candidate_sha256'] == expected_digest, 'report candidate mismatch')
        reconcile(receipt, base=base, candidate=candidate, tree=tree, now=100)
        if fault == 'owner-moved':
            git(owner, 'commit', '--allow-empty', '-m', 'another owner decision')
        # Handoff gate: the owner branch ref, not only the checkout HEAD, must still
        # be the recorded base. A ref that moved during verification is refused.
        require(git(owner, 'symbolic-ref', 'HEAD') == 'refs/heads/owner', 'owner moved')
        require(git(owner, 'rev-parse', 'refs/heads/owner') == base, 'owner moved')
        require(git(owner, 'rev-parse', 'HEAD') == base, 'owner moved')
        scope(owner, base, candidate)
        git(owner, 'merge', '--ff-only', candidate)
        require(git(owner, 'rev-parse', 'refs/heads/owner') == candidate, 'owner moved')
        require(git(owner, 'rev-parse', 'HEAD^{tree}') == tree, 'integrated tree mismatch')
        # Separate invocation on a fresh checkout of the integrated result.
        integrated = top / 'integrated-verifier'
        git(owner, 'worktree', 'add', '--detach', str(integrated), 'HEAD')
        if fault in ('post-merge', 'post-merge-committed'):
            (integrated / 'candidate.json').write_text('{"mode":"unfiltered"}\n')
            if fault == 'post-merge-committed':
                git(integrated, 'add', 'candidate.json')
                git(integrated, 'commit', '-m', 'clean semantic regression')
        final = verify(integrated)
        require(git(owner, 'rev-parse', 'refs/heads/owner') == candidate, 'owner moved')
        require(git(integrated, 'rev-parse', 'HEAD') == candidate, 'integrated commit mismatch')
        require(git(integrated, 'rev-parse', 'HEAD^{tree}') == tree, 'integrated tree mismatch')
        require(not git(integrated, 'status', '--porcelain', '--untracked-files=all'), 'dirty verifier after checks')
        require(final['candidate_sha256'] == expected_digest, 'integrated candidate mismatch')
        require(final == report, 'revalidation disagreement')
        count = git(owner, 'worktree', 'list', '--porcelain').count('worktree ')
        for worktree in (integrated, verifier, implementer):
            git(owner, 'worktree', 'remove', str(worktree))
        return {'status': 'accepted', 'worktrees_observed': count,
                'protected_tests': sorted(final['tests']), 'post_merge_revalidated': True,
                'worker_kind': 'deterministic offline functions', 'base': base,
                'candidate': candidate, 'tree': tree}


if __name__ == '__main__':
    positive = run()
    require(positive.get('status') == 'accepted', 'positive decision mismatch')
    require(positive.get('post_merge_revalidated') is True, 'positive verification missing')
    require(positive.get('worktrees_observed') == 4, 'workspace accounting mismatch')
    rejected = []
    for fault in ('scope', 'symlink', 'dirty', 'stale', 'mismatch', 'tree', 'report', 'report-digest', 'post-merge', 'owner-moved', 'post-merge-committed'):
        try:
            run(fault)
        except RuntimeError:
            rejected.append(fault)
        else:
            raise RuntimeError('negative case accepted: ' + fault)
    print(json.dumps({'positive': positive, 'rejected': rejected}, indent=2))
