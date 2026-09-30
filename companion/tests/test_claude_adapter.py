"""Fake CLI transport only: no live model or credential used."""
import json
import subprocess

import pytest

from patchpilot.claude_adapter import repair_fixture


@pytest.mark.parametrize('candidate,expected', [({'increment': 1}, 'verified'),
                                               ({'increment': 0}, 'process_failed'),
                                               ({'increment': True}, 'evidence_invalid'),
                                               ('invalid-envelope', 'evidence_invalid'),
                                               ({'path': '../secret'}, 'evidence_invalid')])
def test_fixture_transport_and_actual_gate(tmp_path, monkeypatch, candidate, expected):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'fixture-not-a-secret')
    monkeypatch.setenv('PATCHPILOT_CONFIRMED_API_CAP', 'yes')
    original = subprocess.run
    calls = []
    def run(argv, **kwargs):
        if argv[0] != 'fake-claude':
            return original(argv, **kwargs)
        calls.append(argv)
        assert '--dangerously-skip-permissions' not in argv
        assert argv[argv.index('--permission-mode') + 1] == 'default'
        assert argv[argv.index('--tools') + 1] == ''
        assert argv[argv.index('--max-budget-usd') + 1] == '0.1'
        assert str(kwargs['cwd']).startswith('/private/var/') or 'patchpilot-public-fixture-' in str(kwargs['cwd'])
        if candidate == 'invalid-envelope':
            return subprocess.CompletedProcess(argv, 0, '[]', '')
        return subprocess.CompletedProcess(argv, 0, json.dumps({'subtype': 'success', 'result': json.dumps(candidate)}), '')
    monkeypatch.setattr(subprocess, 'run', run)
    result = repair_fixture(tmp_path / 'receipts', executable='fake-claude')
    assert result['status'] == expected
    assert len(calls) == 1
    assert (tmp_path / 'receipts/adapter-receipt.json').is_file()


@pytest.mark.parametrize('failure,expected', [(subprocess.TimeoutExpired('fake', 1), 'timeout'),
                                             (FileNotFoundError('fake'), 'launch_error')])
def test_adapter_transport_failure(tmp_path, monkeypatch, failure, expected):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'fixture-not-a-secret')
    monkeypatch.setenv('PATCHPILOT_CONFIRMED_API_CAP', 'yes')
    original = subprocess.run
    def run(argv, **kwargs):
        if argv[0] == 'fake-claude':
            raise failure
        return original(argv, **kwargs)
    monkeypatch.setattr(subprocess, 'run', run)
    assert repair_fixture(tmp_path / 'receipts', executable='fake-claude')['status'] == expected


@pytest.mark.parametrize('kwargs', [{'budget_usd': 1}, {'command_seconds': 21},
                                  {'loop_seconds': 31}, {'budget_usd': float('nan')}])
def test_adapter_rejects_unbounded_parameters(tmp_path, kwargs):
    with pytest.raises(ValueError):
        repair_fixture(tmp_path / 'receipts', **kwargs)


def test_adapter_requires_api_and_cap_confirmation(tmp_path, monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    with pytest.raises(ValueError, match='API-key'):
        repair_fixture(tmp_path / 'receipts')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'fixture-not-a-secret')
    monkeypatch.delenv('PATCHPILOT_CONFIRMED_API_CAP', raising=False)
    with pytest.raises(ValueError, match='confirm'):
        repair_fixture(tmp_path / 'receipts')
