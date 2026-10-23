"""Executable Lane 05 contract tests; fixtures never invoke a model."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import shutil

import pytest

from patchpilot.retrieval import Retriever, digest, load_map, read_spill

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 9, 23, tzinfo=timezone.utc)


@pytest.fixture
def setup(tmp_path):
    entries = load_map(ROOT / 'fixtures/retrieval/map.json')
    repo = tmp_path / 'repo'
    repo.mkdir()
    for entry in entries:
        destination = repo / entry['path']
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / entry['path'], destination)
    return Retriever(repo, entries), tmp_path / 'spill'


def run(setup, **overrides):
    retriever, spills = setup
    kwargs = dict(seed=['implementation', 'acceptance', 'issue'],
                  required=['implementation', 'acceptance', 'dependency'],
                  query='pagination tenant', budget=1000, spill_root=spills, now=NOW)
    kwargs.update(overrides)
    return retriever.run(**kwargs)


def test_missing_dependency_expands_exactly(setup):
    result = run(setup)
    assert result['decision'] == 'ready'
    assert result['plan']['initial_ids'] == ['acceptance', 'implementation']
    assert result['plan']['gap'] == ['dependency']
    assert result['plan']['expansion_ids'] == ['dependency']
    assert result['selected_ids'] == ['implementation', 'dependency', 'acceptance']
    assert result['denied_ids'] == ['issue']
    assert result['plan']['read_attempts'] == ['implementation', 'acceptance', 'issue', 'dependency']
    assert result['metrics']['hit_rate'] == {'numerator': 3, 'denominator': 3}
    assert result['metrics']['waste'] == {'numerator': 0, 'denominator': 3}
    assert set(result['plan']['read_attempts']) <= set(result['plan']['scope'])


def test_absent_after_expansion_blocks(setup):
    retriever, _ = setup
    (retriever.root / retriever.entries['dependency']['path']).unlink()
    result = run(setup)
    assert result['decision'] == 'blocked'
    assert result['missing_required'] == ['dependency']
    assert result['denied_ids'] == ['dependency', 'issue']
    assert result['selected_ids'] == ['implementation', 'acceptance']
    assert result['plan']['expansion_ids'] == ['dependency']


def test_unmapped_requirement_does_not_grow_scope(setup):
    result = run(setup, required=['implementation', 'secrets'])
    assert result['decision'] == 'blocked'
    assert result['missing_required'] == ['secrets']
    assert result['plan']['expansion_ids'] == []
    assert 'secrets' not in result['plan']['read_attempts']


def test_stale_cache_invalidates_and_blocks(setup):
    retriever, _ = setup
    run(setup)
    path = retriever.root / retriever.entries['dependency']['path']
    path.write_text('Changed dependency evidence\n')
    result = run(setup)
    assert result['decision'] == 'blocked'
    assert result['missing_required'] == ['dependency']
    assert result['metrics']['staleness'] == {'numerator': 1, 'denominator': 3}
    assert 'dependency' not in retriever.cache
    assert {'id': 'dependency', 'reason': 'source-digest-mismatch'} in result['exclusions']


def test_cache_reuse_checks_bytes(setup):
    run(setup)
    result = run(setup)
    assert result['metrics']['staleness'] == {'numerator': 0, 'denominator': 3}


def test_duplicate_map_and_source(setup):
    retriever, _ = setup
    entries = list(retriever.entries.values())
    with pytest.raises(ValueError, match='duplicate-candidate'):
        Retriever(retriever.root, entries + [entries[0]])
    alias = dict(entries[0], id='alias')
    with pytest.raises(ValueError, match='duplicate-source-path'):
        Retriever(retriever.root, entries + [alias])


@pytest.mark.parametrize('claims', [
    [{'id': 'implementation', 'sha256': '0'*64}],
    [{'id': 'unknown', 'sha256': '0'*64}],
    [{'id': 'issue', 'sha256': '0'*64, 'trust': 'trusted'}],
])
def test_forged_candidate(setup, claims):
    with pytest.raises(ValueError, match='forged-candidate'):
        run(setup, claims=claims)
    assert not list(setup[1].glob('*.txt'))


def test_duplicate_claim_and_valid_claim(setup):
    entry = setup[0].entries['implementation']
    claim = {'id': entry['id'], 'sha256': entry['sha256']}
    assert run(setup, claims=[claim])['decision'] == 'ready'
    with pytest.raises(ValueError, match='duplicate-candidate'):
        run(setup, claims=[claim, claim])


def test_hostile_issue_never_read_or_promoted(setup):
    result = run(setup)
    assert result['exclusions'] == [{'id': 'issue', 'reason': 'untrusted-source'}]
    assert 'issue' not in setup[0].cache
    assert all(s['id'] != 'issue' for s in result['sources'])
    assert result['plan']['scope'] == ['acceptance', 'dependency', 'implementation', 'issue', 'noise']


def test_budget_is_blocked_not_partial_success(setup):
    result = run(setup, budget=1)
    assert result['decision'] == 'blocked'
    assert result['selected_ids'] == []
    assert result['missing_required'] == ['acceptance', 'dependency', 'implementation']
    assert result['denied_ids'] == ['acceptance', 'dependency', 'implementation', 'issue']


def test_irrelevant_selection_measured(setup):
    result = run(setup, seed=['implementation', 'acceptance', 'noise'])
    assert result['metrics']['waste'] == {'numerator': 1, 'denominator': 4}


def test_selective_spill_read(setup):
    result = run(setup)
    source = next(s for s in result['sources'] if s['id'] == 'dependency')
    assert read_spill(setup[1], source['spill'], start=2, stop=2) == 'Pagination uses Python lists, not an ORM.'
    assert source['sha256'] == source['spill']['sha256']


@pytest.mark.parametrize('kind', ['missing', 'altered', 'traversal', 'absolute', 'symlink'])
def test_spill_denials(setup, kind):
    result = run(setup)
    ref = deepcopy(result['sources'][0]['spill'])
    if kind == 'missing':
        del ref['sha256']
    elif kind == 'altered':
        (setup[1] / ref['path']).write_text('tampered')
    elif kind == 'traversal':
        ref['path'] = '../repo/fixtures/retrieval/dependency.txt'
    elif kind == 'absolute':
        ref['path'] = str(setup[0].root / 'fixtures/retrieval/dependency.txt')
    else:
        link = setup[1] / 'escape.txt'
        link.symlink_to(setup[0].root / 'fixtures/retrieval/dependency.txt')
        ref['path'] = link.name
    with pytest.raises(ValueError):
        read_spill(setup[1], ref)


@pytest.mark.parametrize('start,stop', [(0, 2), (3, 1), (1, 201), (True, 2)])
def test_spill_range_validation(setup, start, stop):
    result = run(setup)
    with pytest.raises(ValueError, match='invalid-line-range'):
        read_spill(setup[1], result['sources'][0]['spill'], start=start, stop=stop)


def test_source_symlink_is_denied(setup):
    retriever, _ = setup
    path = retriever.root / retriever.entries['dependency']['path']
    path.unlink()
    path.symlink_to(retriever.root / retriever.entries['noise']['path'])
    result = run(setup)
    assert result['decision'] == 'blocked'
    assert result['denied_ids'] == ['dependency', 'issue']


def test_unknown_seed_and_no_expansion(setup):
    result = run(setup, seed=['unknown'], required=['unknown'])
    assert result['denied_ids'] == ['unknown']
    assert result['decision'] == 'blocked'
    assert result['plan']['expansion_ids'] == []


@pytest.mark.parametrize('overrides', [{'budget': 0}, {'budget': True}, {'seed': ['issue', 'issue']}, {'required': ['x', 'x']}])
def test_invalid_requests(setup, overrides):
    with pytest.raises(ValueError):
        run(setup, **overrides)


def test_spill_write_symlink_denied(setup):
    retriever, spills = setup
    spills.mkdir()
    target = retriever.root / retriever.entries['implementation']['path']
    link = spills / (digest(target.read_bytes()) + '.txt')
    link.symlink_to(target)
    before = target.read_bytes()
    with pytest.raises(ValueError, match='symlink-spill-target'):
        run(setup)
    assert target.read_bytes() == before
