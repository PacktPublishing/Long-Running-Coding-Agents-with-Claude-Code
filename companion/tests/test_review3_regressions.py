"""Deadline/setup regressions. No live model calls."""
import json
import subprocess
from pathlib import Path

import pytest

from patchpilot.contract import TaskContract
from patchpilot.replay import replay_actions
from patchpilot.claude_adapter import repair_fixture


@pytest.mark.parametrize('trace', ['', '{"tool":"read"}\n'])
def test_terminal_deadline_overrides_exhaustion(tmp_path, monkeypatch, trace):
    import patchpilot.replay as replay
    contract = TaskContract.from_json(
        Path(__file__).parents[1] / 'examples/pagination-contract.json')
    clock = [0.0]
    monkeypatch.setattr(replay.time, 'monotonic', lambda: clock[0])
    original_load = replay._load_actions
    original_append = replay.EventStore.append
    def load(path):
        actions = original_load(path)
        if not actions:
            clock[0] = contract.max_elapsed_seconds
        return actions
    def append(store, event):
        original_append(store, event)
        if event['type'] == 'action_replayed':
            clock[0] = contract.max_elapsed_seconds
    monkeypatch.setattr(replay, '_load_actions', load)
    monkeypatch.setattr(replay.EventStore, 'append', append)
    path = tmp_path / 'actions.jsonl'
    path.write_text(trace)
    result = replay_actions(contract, path, tmp_path / 'run')
    assert result.status == 'stopped'
    assert result.stop_reason == 'loop_timeout'


@pytest.mark.parametrize('failure,expected', [
    (subprocess.CalledProcessError(1, ['git', 'init']), 'launch_error'),
    (subprocess.TimeoutExpired(['git', 'init'], 2), 'timeout'),
    (OSError('fixture setup unavailable'), 'launch_error'),
])
def test_setup_failure_emits_receipt_without_model_attempt(tmp_path, monkeypatch, failure, expected):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'fixture-not-a-secret')
    monkeypatch.setenv('PATCHPILOT_CONFIRMED_API_CAP', 'yes')
    original = subprocess.run
    def fail(argv, **kwargs):
        if argv[:2] == ['git', 'init']:
            raise failure
        assert argv[0] != 'must-not-launch'
        return original(argv, **kwargs)
    monkeypatch.setattr(subprocess, 'run', fail)
    run_dir = tmp_path / 'receipts'
    result = repair_fixture(run_dir, executable='must-not-launch')
    assert result['status'] == expected
    assert result['attempts'] == 0
    assert json.loads((run_dir / 'adapter-receipt.json').read_text()) == result
