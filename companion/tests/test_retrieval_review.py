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


def test_fact_beyond_prefix_needs_a_longer_reviewed_range(tmp_path):
    from patchpilot.retrieval import read_spill
    path = 'fixtures/retrieval/fact-beyond-prefix.txt'
    entry = dict(id='fact', path=path, sha256=digest((ROOT / path).read_bytes()),
                 revision='prefix-exercise-v1', origin='repository', relevant=True,
                 excerpt_lines=2)
    options = dict(seed=['fact'], required=['fact'], query='continuation',
                   budget=1000, spill_root=tmp_path / 'spill', now=NOW)
    short = Retriever(ROOT, [entry]).run(**options)
    assert short['decision'] == 'ready'
    ref = short['sources'][0]['spill']
    assert 'event_id' not in read_spill(options['spill_root'], ref, stop=2)
    assert 'event_id' in read_spill(options['spill_root'], ref, start=3, stop=3)
    full = Retriever(ROOT, [dict(entry, excerpt_lines=3)]).run(**options)
    assert full['sources'][0]['excerpt_sha256'] != short['sources'][0]['excerpt_sha256']


def test_one_100kb_line_is_blocked_before_spilling(tmp_path):
    path = tmp_path / 'long.txt'
    path.write_bytes(b'x' * 100_000)
    entry = dict(id='long', path=path.name, sha256=digest(path.read_bytes()),
                 revision='long-v1', origin='repository', excerpt_lines=1)
    result = Retriever(tmp_path, [entry]).run(seed=['long'], required=['long'],
        query='x', budget=100000, spill_root=tmp_path / 'spill', now=NOW)
    assert result['decision'] == 'blocked'
    assert result['exclusions'] == [{'id': 'long', 'reason': 'source-unavailable-or-unsafe'}]
    assert not list((tmp_path / 'spill').iterdir())


def test_byte_cost_and_excerpt_and_package_caps(tmp_path):
    entries = []
    for index in range(5):
        data = ('x' * 4000 + '\n') * 4
        path = tmp_path / f'{index}.txt'
        path.write_text(data)
        entries.append(dict(id=str(index), path=path.name, sha256=digest(data.encode()),
                            revision='bytes-v1', origin='repository', excerpt_lines=4))
    ids = [e['id'] for e in entries]
    options = dict(seed=ids, required=ids, query='x', budget=100000,
                   spill_root=tmp_path / 'spill', now=NOW)
    blocked = Retriever(tmp_path, entries).run(**options)
    assert blocked['decision'] == 'blocked'
    assert {e['reason'] for e in blocked['exclusions']} == {'required-evidence-exceeds-budget'}
    ready = Retriever(tmp_path, entries[:1]).run(**dict(options, seed=ids[:1], required=ids[:1]))
    assert ready['metrics']['estimated_input_units'] == 4001
    path = tmp_path / '0.txt'
    path.write_text(('x' * 4000 + '\n') * 5)
    oversized = dict(entries[0], sha256=digest(path.read_bytes()), excerpt_lines=5)
    result = Retriever(tmp_path, [oversized]).run(**dict(options, seed=['0'], required=['0']))
    assert result['exclusions'] == [{'id': '0', 'reason': 'excerpt-byte-limit'}]


def test_printed_lab_uses_approved_map_and_refuses_stale_handoff(tmp_path):
    import json
    import subprocess
    import sys
    import pytest
    repo = tmp_path / 'companion'
    shutil.copytree(ROOT / 'fixtures', repo / 'fixtures')
    scripts = ROOT / 'examples/chapter05'
    def invoke(script, *args):
        return subprocess.run([sys.executable, str(scripts / script), *map(str, args)],
                              cwd=repo, capture_output=True, text=True)
    approved = tmp_path / 'map.json'
    assert invoke('approve_map.py', approved).returncode == 0
    before = approved.read_bytes()
    assert invoke('approve_map.py', approved).returncode != 0
    assert approved.read_bytes() == before
    entries = json.loads(before)
    for entry in entries['entries']:
        entry['excerpt_lines'] = 3
    short_map = tmp_path / 'short.json'
    short_map.write_text(json.dumps(entries))
    out = tmp_path / 'ready'
    assert invoke('build_context.py', short_map, out, 1000).returncode == 0
    assert invoke('build_context.py', short_map, out, 1000).returncode != 0
    assert invoke('build_context.py', approved, tmp_path / 'budget', 1).returncode == 2
    dependency = repo / 'fixtures/retrieval/dependency.txt'
    dependency.write_text('Changed after approval\n')
    changed = tmp_path / 'changed'
    assert invoke('build_context.py', approved, changed, 1000).returncode == 2
    assert not (changed / 'prompt.txt').exists()
    result = json.loads((changed / 'manifest.json').read_text())
    assert {'id': 'dependency', 'reason': 'source-digest-mismatch'} in result['exclusions']


def test_chapter05_printed_scripts_match_companion():
    import re
    import pytest
    if not (ROOT.parent / 'manuscript').is_dir():
        pytest.skip('manuscript is not in this repository')
    chapter = next((ROOT.parent / 'manuscript').glob('chapter-05-*.md')).read_text()
    blocks = re.findall(r'```python\n(.*?)\n```', chapter, re.S)
    for name in ('approve_map.py', 'build_context.py'):
        assert (ROOT / 'examples/chapter05' / name).read_text().strip() in blocks
