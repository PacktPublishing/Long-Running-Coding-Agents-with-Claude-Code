"""Regression tests for process-local identities, not hostile-worker containment."""
from pathlib import Path
import sys

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
sys.path.insert(0, str(EXAMPLES))
import chapter_12_demo as recovery
import chapter_13_demo as handoff


def test_settled_attempt_identity_cannot_be_reused():
    budget = recovery.Budget(20, 5)
    budget.reserve('attempt', 4)
    budget.settle('attempt', 3)
    before = (budget.calls, budget.observed, dict(budget.held))
    with pytest.raises(ValueError, match='unique nonempty attempt identity'):
        budget.reserve('attempt', 4)
    assert (budget.calls, budget.observed, budget.held) == before
    with pytest.raises(ValueError, match='unknown or already settled'):
        budget.settle('attempt', 3)
    assert budget.observed == 3


def test_denied_reservation_does_not_consume_identity():
    budget = recovery.Budget(10, 5)
    budget.reserve('first', 8)
    with pytest.raises(RuntimeError, match='admission denied'):
        budget.reserve('later', 4)
    budget.settle('first', 2)
    budget.reserve('later', 4)
    assert budget.calls == 2
    assert budget.held == {'later': 4}


@pytest.mark.parametrize('mutation', ['empty-commit', 'readme-change'])
def test_post_merge_passing_content_cannot_replace_revision(monkeypatch, mutation):
    original = handoff.verify

    def substituted_checkout(root):
        if root.name == 'integrated-verifier':
            if mutation == 'readme-change':
                (root / 'README').write_text('unapproved but behaviorally irrelevant\n')
                handoff.git(root, 'add', 'README')
            handoff.git(root, 'commit', '--allow-empty', '-m', 'substituted verification revision')
        return original(root)

    monkeypatch.setattr(handoff, 'verify', substituted_checkout)
    with pytest.raises(RuntimeError, match='integrated (commit|tree) mismatch'):
        handoff.run()
