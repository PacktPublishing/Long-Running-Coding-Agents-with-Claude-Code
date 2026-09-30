import json
import sys
from pathlib import Path

import pytest

from patchpilot.verifier import run_verifier, validate_junit

CASE = '<testcase classname="test_gate" name="test_required"/>'

@pytest.mark.parametrize('xml', [
    '<testsuites>' + CASE + '</testsuites>',
    '<testsuite tests="0">' + CASE + '</testsuite>',
    '<testsuite failures="1">' + CASE + '</testsuite>',
    '<testsuite><garbage>' + CASE + '</garbage></testsuite>',
    '<testsuite>' + CASE + '<unknown/></testsuite>',
    '<testsuite>',
    '<!DOCTYPE testsuite><testsuite>' + CASE + '</testsuite>',
])
def test_invalid_junit_structure_or_counts(tmp_path, xml):
    path = tmp_path / 'report.xml'
    path.write_text(xml)
    assert not validate_junit(path, ('test_gate::test_required',))['valid']


def test_invalid_utf8_is_invalid_evidence(tmp_path):
    path = tmp_path / 'report.xml'
    path.write_bytes(b'\xff')
    assert not validate_junit(path, ('test_gate::test_required',))['valid']


def test_no_tests_is_not_acceptance(tmp_path):
    receipt = run_verifier([sys.executable, '-m', 'pytest', '-q', str(tmp_path)], tmp_path, 10,
                           required_test_ids=('test_gate::test_required',))
    assert receipt.status == 'process_failed'
    assert receipt.exit_code == 5
    assert receipt.junit['valid'] is False


def test_import_os_exit_is_not_acceptance(tmp_path):
    (tmp_path / 'test_gate.py').write_text('import os; os._exit(0)\n')
    receipt = run_verifier([sys.executable, '-m', 'pytest', '-q', str(tmp_path)], tmp_path, 10,
                           required_test_ids=('test_gate::test_required',))
    assert receipt.status == 'evidence_invalid'
    assert receipt.exit_code == 0


def test_junit_rejects_symlink(tmp_path):
    target = tmp_path / 'target'
    target.write_text('<testsuite>' + CASE + '</testsuite>')
    path = tmp_path / 'report.xml'
    path.symlink_to(target)
    assert not validate_junit(path, ('test_gate::test_required',))['valid']


def test_external_output_symlink_into_workspace(tmp_path, monkeypatch):
    from patchpilot.cli import require_external_run_dir
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    link = tmp_path / 'external'
    link.symlink_to(workspace, target_is_directory=True)
    monkeypatch.chdir(workspace)
    with pytest.raises(ValueError):
        require_external_run_dir(link / 'run')


def test_loop_budget_dominates_command_budget(tmp_path, monkeypatch):
    import patchpilot.cli as cli
    from patchpilot.contract import TaskContract
    contract = TaskContract('test', ('src',), (), (('test',),), 1, 3, 2, 10)
    monkeypatch.setattr(cli, 'collect_provenance', lambda *args: {})
    clock = iter((0, 1, 4))
    monkeypatch.setattr(cli.time, 'monotonic', lambda: next(clock))
    def verify(argv, cwd, timeout, **kwargs):
        assert timeout == 2
        from types import SimpleNamespace
        return SimpleNamespace(status='timeout', as_dict=lambda: {'status': 'timeout', 'sha256': 'x'})
    monkeypatch.setattr(cli, 'run_verifier', verify)
    assert cli._verify(contract, Path('unused'), tmp_path / 'run') == cli.OUTCOME_CODES['loop_timeout']


def test_replay_wall_budget(tmp_path, monkeypatch):
    import patchpilot.replay as replay
    from patchpilot.contract import TaskContract
    contract = TaskContract('test', ('src',), (), (('test',),), 10, 1, 2)
    actions = tmp_path / 'actions.jsonl'
    actions.write_text('{}\n')
    clock = iter((0, 2, 2))
    monkeypatch.setattr(replay.time, 'monotonic', lambda: next(clock))
    result = replay.replay_actions(contract, actions, tmp_path / 'run')
    assert result.stop_reason == 'loop_timeout'
    assert result.iterations == 0
