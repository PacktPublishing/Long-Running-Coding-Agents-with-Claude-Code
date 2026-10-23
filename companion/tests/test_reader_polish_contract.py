"""Resource-policy regressions. All model transports are intercepted locally."""
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from patchpilot.circuit import RepeatedActionCircuitBreaker, action_fingerprint
from patchpilot.claude_adapter import repair_fixture
from patchpilot.contract import TaskContract
from patchpilot.replay import replay_actions

EXAMPLE = Path(__file__).resolve().parents[1] / 'examples/pagination-contract.json'


def contract(**changes):
    return replace(TaskContract.from_json(EXAMPLE), **changes)


@pytest.mark.parametrize('value', [-1, True, '0.1', None, float('nan'), float('inf')])
def test_invalid_spend_rejected_by_constructor_and_loader(tmp_path, value):
    with pytest.raises(ValueError):
        contract(max_model_spend_usd=value)
    raw = json.loads(EXAMPLE.read_text())
    raw['max_model_spend_usd'] = value
    path = tmp_path / 'contract.json'
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        TaskContract.from_json(path)


@pytest.mark.parametrize('value', ['', '   ', None, 7, True])
def test_invalid_escalation_owner(tmp_path, value):
    with pytest.raises(ValueError):
        contract(escalation_owner=value)
    raw = json.loads(EXAMPLE.read_text())
    raw['escalation_owner'] = value
    path = tmp_path / 'contract.json'
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        TaskContract.from_json(path)


@pytest.mark.parametrize('field', ['max_model_spend_usd', 'escalation_owner', 'max_elapsed_seconds'])
def test_json_requires_explicit_resource_policy(tmp_path, field):
    raw = json.loads(EXAMPLE.read_text())
    del raw[field]
    path = tmp_path / 'contract.json'
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match=field):
        TaskContract.from_json(path)


def test_zero_or_insufficient_budget_prevents_any_process(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('resource rejection must happen before process launch')
    monkeypatch.setattr(subprocess, 'run', forbidden)
    for policy in (contract(), contract(max_model_spend_usd=0.01)):
        with pytest.raises(ValueError, match='escalate to repository-maintainer'):
            repair_fixture(tmp_path / 'unused', resource_contract=policy)
    assert not (tmp_path / 'unused').exists()


def test_adapter_applies_resource_bounds_and_routes_failure(tmp_path, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'fixture-not-a-secret')
    monkeypatch.setenv('PATCHPILOT_CONFIRMED_API_CAP', 'yes')
    original = subprocess.run
    calls = []
    def transport(argv, **kwargs):
        if argv[0] == 'fake-claude':
            calls.append((argv, kwargs))
            return subprocess.CompletedProcess(argv, 1, '', 'fixture refusal')
        return original(argv, **kwargs)
    monkeypatch.setattr(subprocess, 'run', transport)
    policy = contract(max_model_spend_usd=0.05, command_timeout_seconds=2,
                      max_elapsed_seconds=5, escalation_owner='fixture-owner')
    result = repair_fixture(tmp_path / 'run', budget_usd=0.05,
                            executable='fake-claude', resource_contract=policy)
    assert len(calls) == 1
    argv, kwargs = calls[0]
    assert argv[argv.index('--max-budget-usd') + 1] == '0.05'
    assert 0 < kwargs['timeout'] <= 2
    assert result['status'] == 'model_failed'
    assert result['escalation_owner'] == 'fixture-owner'
    assert result['escalation_required'] is True
    assert result['spend_accounting'] == 'unmeasured'
    assert 'actual_cost_usd' not in result


def test_example_limits_and_required_identities():
    policy = contract()
    assert (policy.max_elapsed_seconds, policy.command_timeout_seconds) == (30, 10)
    assert policy.max_iterations == 4
    assert policy.max_model_spend_usd == 0
    assert len(policy.required_test_ids) == 4
    with pytest.raises(ValueError, match='distinct'):
        replace(policy, required_test_ids=('duplicate', 'duplicate'))


def test_state_fingerprint_and_breaker_use_supplied_digest():
    a = {'tool': 'read', 'path': 'a.py'}
    reordered = {'path': 'a.py', 'tool': 'read'}
    assert action_fingerprint(a, 'tree-a') == action_fingerprint(reordered, 'tree-a')
    assert action_fingerprint(a, 'tree-a') != action_fingerprint(a, 'tree-b')
    breaker = RepeatedActionCircuitBreaker(2)
    assert breaker.record(a, 'tree-a') is False
    assert breaker.record(reordered, 'tree-a') is True
    assert breaker.record(a, 'tree-b') is False


def test_replay_uses_inert_state_and_records_escalation(tmp_path):
    actions = tmp_path / 'actions.jsonl'
    actions.write_text('{"tool":"read","path":"a.py"}\n'
                       '{"path":"a.py","tool":"read"}\n')
    run = tmp_path / 'run'
    result = replay_actions(contract(escalation_owner='fixture-owner'), actions, run)
    state = json.loads((run / 'final-state.json').read_text())
    assert result.stop_reason == 'max_repeated_action'
    assert state['escalation_required'] is True
    assert state['escalation_owner'] == 'fixture-owner'
    assert state['model_spend_usd'] is None
    assert state['spend_accounting'] == 'not_applicable_inert_replay'
