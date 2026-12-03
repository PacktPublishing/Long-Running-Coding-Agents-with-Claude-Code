"""Adversarial regressions for independent review R1-R4, including real -O CLIs."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
from patchpilot.retrieval import Retriever, digest, read_spill

ROOT = Path(__file__).resolve().parents[1]


def load(relative):
    spec = importlib.util.spec_from_file_location('correction_target', ROOT / relative)
    if spec is None or spec.loader is None:
        raise RuntimeError('missing-script')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


V = load('skills/patchpilot-verify/scripts/verify.py')
GOOD = json.loads((V.ROOT / 'fixtures/accepted.json').read_text())


@pytest.mark.parametrize('existing', ['hardlink', 'correct', 'corrupt'])
def test_spill_never_truncates_existing_inode(tmp_path, existing):
    repo, spills = tmp_path / 'repo', tmp_path / 'spills'
    repo.mkdir(); spills.mkdir()
    data = b'required evidence\n'
    (repo / 'source').write_bytes(data)
    outside = tmp_path / 'outside'
    outside.write_bytes(b'DO NOT OVERWRITE\n')
    target = spills / (digest(data) + '.txt')
    if existing == 'hardlink':
        os.link(outside, target)
    else:
        target.write_bytes(data if existing == 'correct' else b'corrupt')
    # Hold the original inode open, even when its directory entry is replaced.
    with target.open('rb') as old:
        before = old.read()
        result = Retriever(repo, [dict(id='required', path='source', sha256=digest(data),
                                      revision='v1', origin='repository')]).run(
            seed=['required'], required=['required'], query='', budget=10, spill_root=spills)
        old.seek(0)
        assert old.read() == before
    assert result['decision'] == 'ready'
    assert outside.read_bytes() == b'DO NOT OVERWRITE\n'
    assert target.read_bytes() == data
    assert read_spill(spills, result['sources'][0]['spill']) == 'required evidence'
    assert list(spills.glob('.spill-*')) == []


def test_failed_spill_replace_preserves_existing_and_cleans_temp(tmp_path, monkeypatch):
    repo, spills = tmp_path / 'repo', tmp_path / 'spills'
    repo.mkdir(); spills.mkdir()
    data = b'evidence'
    (repo / 'source').write_bytes(data)
    target = spills / (digest(data) + '.txt')
    target.write_bytes(b'old')
    def fail(*args):
        raise OSError('injected replace failure')
    monkeypatch.setattr('patchpilot.retrieval.os.replace', fail)
    with pytest.raises(OSError, match='injected'):
        Retriever(repo, [dict(id='r', path='source', sha256=digest(data), revision='v1', origin='repository')]).run(
            seed=['r'], required=['r'], query='', budget=10, spill_root=spills)
    assert target.read_bytes() == b'old'
    assert list(spills.glob('.spill-*')) == []


def malformed(kind, verifier=True):
    if kind == 'deep':
        return ('[' * 1100 + '0' + ']' * 1100).encode()
    if kind == 'encoding':
        return b'\xff'
    if kind == 'oversized':
        return b' ' * 65537
    if verifier:
        value = json.dumps(GOOD)
        prior = 'slice-first' if kind == 'contradictory' else 'tenant-first'
        return value.replace('"mode": "tenant-first"', f'"mode":"{prior}","mode":"tenant-first"').encode()
    return b'{"schema_version":"1.0.0","observed_test_ids":["alpha-page-exact"],"observed_test_ids":[]}'


@pytest.mark.parametrize('flags', [[], ['-O']], ids=['normal', 'optimized'])
@pytest.mark.parametrize('boundary', ['diagnose', 'verify', 'worker'])
@pytest.mark.parametrize('kind', ['contradictory', 'duplicate-same', 'deep', 'encoding', 'oversized'])
def test_malformed_cli_structured_failure(flags, boundary, kind, tmp_path):
    name = 'diagnose' if boundary == 'diagnose' else 'verify'
    script = ROOT / f'skills/patchpilot-{name}/scripts/{name}.py'
    data = malformed(kind, name == 'verify')
    if boundary == 'diagnose' and kind == 'duplicate-same':
        data = b'{"schema_version":"1.0.0","observed_test_ids":[],"observed_test_ids":[]}'
    path = tmp_path / 'input.json'
    path.write_bytes(data)
    command = [sys.executable, *flags, str(script), '--worker' if boundary == 'worker' else str(path)]
    result = subprocess.run(command, input=data if boundary == 'worker' else None, capture_output=True, timeout=5)
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)['status'] == 'blocked'
    assert json.loads(result.stdout)['reason'] == 'invalid-input-or-reference'
    assert not result.stderr


@pytest.mark.parametrize('kind', ['contradictory', 'duplicate-same', 'deep', 'encoding', 'oversized', 'duplicate-digest'])
def test_parent_rejects_malformed_worker_report(kind, monkeypatch):
    if kind in ('contradictory', 'duplicate-same', 'duplicate-digest'):
        raw = json.dumps(V.worker(GOOD))
        if kind == 'duplicate-digest':
            raw = raw.replace('"candidate_sha256":', '"candidate_sha256":"forged","candidate_sha256":')
        else:
            prior = 'false' if kind == 'contradictory' else 'true'
            raw = raw.replace('"alpha-page-exact": true', f'"alpha-page-exact":{prior},"alpha-page-exact":true')
        data = raw.encode()
    else:
        data = malformed(kind)
    monkeypatch.setattr(V.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=0, stdout=data))
    result = V.verify(GOOD)
    assert result['status'] == 'blocked'
    assert result['reason'] == 'script-invalid-output'
    assert result['accepted'] is False


@pytest.mark.parametrize('flags', [[], ['-O']], ids=['normal', 'optimized'])
@pytest.mark.parametrize('fault', ['none', 'statuses', 'fixtures'])
def test_demo_runtime_guards(flags, fault):
    code = f'''
import importlib.util
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
spec = importlib.util.spec_from_file_location('demo', {str(ROOT / 'examples/chapter_06_demo.py')!r})
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    shutil.copytree({str(ROOT / 'fixtures/tools')!r}, root / 'fixtures/tools')
    m.__file__ = str(root / 'examples/demo.py')
    Original = m.DiscoveryAdapter
    class Fault:
        def __init__(self, *args): self.real = Original(*args)
        def call(self, *args, **kwargs):
            if {fault!r} == 'statuses':
                return SimpleNamespace(receipt=lambda: {{'status': 'ok'}})
            result = self.real.call(*args, **kwargs)
            if {fault!r} == 'fixtures':
                (root / 'fixtures/tools/changed').write_bytes(b'changed')
            return result
    m.DiscoveryAdapter = Fault
    m.main()
'''
    result = subprocess.run([sys.executable, *flags, '-c', code], capture_output=True, timeout=5)
    if fault == 'none':
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)['fixtures_unchanged'] is True
    else:
        assert result.returncode != 0
        assert not result.stdout
        expected = b'unexpected adapter statuses' if fault == 'statuses' else b'fixtures changed'
        assert expected in result.stderr
