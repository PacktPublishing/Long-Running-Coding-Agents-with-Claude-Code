from concurrent.futures import ThreadPoolExecutor

import pytest

from patchpilot.cli import claim_fresh_run_dir


def test_claim_preserves_existing_evidence(tmp_path):
    evidence = tmp_path / 'events.jsonl'
    evidence.write_text('old evidence\n')
    with pytest.raises(ValueError, match='must be empty'):
        claim_fresh_run_dir(tmp_path)
    assert evidence.read_text() == 'old evidence\n'
    assert not (tmp_path / '.patchpilot-run').exists()


def test_claim_cannot_be_reused(tmp_path):
    run = tmp_path / 'new'
    claim_fresh_run_dir(run)
    assert (run / '.patchpilot-run').read_text() == 'claimed\n'
    with pytest.raises(ValueError, match='must be empty'):
        claim_fresh_run_dir(run)


def test_only_one_cooperating_claim_wins(tmp_path):
    def claim(_):
        try:
            claim_fresh_run_dir(tmp_path / 'race')
            return True
        except ValueError:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(claim, range(16))) == 1
