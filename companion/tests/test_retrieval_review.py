"""Reviewer-lesson regression: required evidence is reserved, not boosted."""
from datetime import datetime, timezone
from pathlib import Path
import shutil

from patchpilot.retrieval import Retriever, digest, load_map

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 9, 23, tzinfo=timezone.utc)


def test_optional_lexical_score_cannot_displace_required_evidence(tmp_path):
    entries = load_map(ROOT / 'fixtures/retrieval/map.json')
    repo = tmp_path / 'repo'
    repo.mkdir()
    for entry in entries:
        dest = repo / entry['path']
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / entry['path'], dest)
    noise = next(e for e in entries if e['id'] == 'noise')
    words = ['word' + str(i) for i in range(400)]
    content = 'noise\n' + ' '.join(words) + '\n'
    (repo / noise['path']).write_text(content)
    noise['sha256'] = digest(content.encode())
    noise['excerpt_lines'] = 1
    retriever = Retriever(repo, entries)
    kwargs = dict(seed=['implementation', 'acceptance', 'noise'],
                  required=['implementation', 'acceptance', 'dependency'],
                  query=' '.join(words), spill_root=tmp_path / 'spill', now=NOW)
    roomy = retriever.run(budget=10000, **kwargs)
    required_cost = sum(e['estimated_tokens'] for e in roomy['compiler']['included']
                        if e['id'] in kwargs['required'])
    result = retriever.run(budget=required_cost, **kwargs)
    assert result['decision'] == 'ready'
    assert set(result['selected_ids']) == set(kwargs['required'])
    assert result['metrics']['estimated_input_units'] == required_cost
    assert {'id': 'noise', 'reason': 'token-budget-exceeded'} in result['exclusions']
    too_small = retriever.run(budget=required_cost - 1, **kwargs)
    assert too_small['decision'] == 'blocked'
    assert too_small['selected_ids'] == []
    assert set(too_small['missing_required']) == set(kwargs['required'])
