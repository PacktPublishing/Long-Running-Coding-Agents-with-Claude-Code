"""One-attempt, tool-free Claude repair of a public, fixed off-by-one fixture.

This is a constrained proposal adapter, not a general autonomous editor. The
controller accepts only an integer literal; it never executes model-authored code.
No project path or arbitrary prompt is accepted. No live evidence is implied by tests.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from .circuit import action_fingerprint
from .contract import TaskContract
from .verifier import run_verifier

PROMPT = ('Repair this public fixture: def next_page(page): return page + 0. '
          'next_page(0) must be 1; next_page(4) must be 5. '
          'Return only JSON with the integer increment, for example {"increment": 2}.')


def repair_fixture(run_dir: Path, *, budget_usd: float = 0.10,
                   command_seconds: float = 20, loop_seconds: float = 30,
                   executable: str = 'claude', resource_contract: TaskContract | None = None) -> dict:
    """Explicit opt-in API-key call; subscription authentication is refused.

    max-budget-usd is a CLI-enforced API budget, not an independent billing cap.
    Operators must separately confirm their provider's cap semantics before use.
    resource_contract applies only resource bounds and the reporting owner. The
    fixed fixture owns its paths and tests; this is not a pagination-task runner.
    """
    for value in (budget_usd, command_seconds, loop_seconds):
        if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
            raise ValueError('budgets must be finite positive numbers')
    if budget_usd > 0.10 or command_seconds > 20 or loop_seconds > 30:
        raise ValueError('fixture adapter limits: $0.10, 20-second command, 30-second loop')
    if resource_contract is not None:
        budget_usd = resource_contract.admit_model_budget(budget_usd)
        command_seconds = min(command_seconds, resource_contract.command_timeout_seconds)
        loop_seconds = min(loop_seconds, resource_contract.max_elapsed_seconds)
    if not os.environ.get('ANTHROPIC_API_KEY'):
        raise ValueError('API-key authentication required; subscription spend cap not established')
    if os.environ.get('PATCHPILOT_CONFIRMED_API_CAP') != 'yes':
        raise ValueError('operator must confirm enforceable API cap semantics before a live call')
    run_dir = run_dir.resolve()
    from .cli import require_external_run_dir
    require_external_run_dir(run_dir)
    run_dir.mkdir(parents=True, exist_ok=False)
    began = time.monotonic()
    result = {'status': 'launch_error', 'attempts': 0, 'budget_usd': budget_usd,
              'evidence_kind': 'cli-invocation', 'fixture': 'public-next-page-v1'}
    result['escalation_owner'] = resource_contract.escalation_owner if resource_contract else 'repository-maintainer'
    result['spend_accounting'] = 'unmeasured'
    try:
        with tempfile.TemporaryDirectory(prefix='patchpilot-public-fixture-') as temporary:
            worktree = Path(temporary)
            # A disposable Git tree; setup failures also need a receipt.
            subprocess.run(['git', 'init', '-q', str(worktree)], check=True,
                           capture_output=True, timeout=min(2, loop_seconds))
            before = 'def next_page(page):\n    return page + 0\n'
            target = worktree / 'pagination.py'
            target.write_text(before)
            test = worktree / 'test_gate.py'
            test.write_text('from pagination import next_page\n'
                            'def test_required():\n'
                            '    assert next_page(0) == 1\n'
                            '    assert next_page(4) == 5\n')
            protected_hash = hashlib.sha256(test.read_bytes()).hexdigest()
            tree = hashlib.sha256((before + test.read_text()).encode()).hexdigest()
            result['action_state_sha256'] = action_fingerprint({'repair': 'pagination.py'}, tree)
            argv = [executable, '--bare', '-p', PROMPT, '--output-format', 'json',
                    '--tools', '', '--permission-mode', 'default', '--disable-slash-commands',
                    '--no-session-persistence', '--setting-sources', '',
                    '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
                    '--max-budget-usd', str(budget_usd)]
            result['argv'] = argv
            remaining = loop_seconds - (time.monotonic() - began)
            if remaining <= 0:
                raise subprocess.TimeoutExpired(argv, loop_seconds)
            result['attempts'] = 1
            completed = subprocess.run(argv, cwd=worktree, capture_output=True, text=True,
                                       timeout=min(command_seconds, remaining), check=False)
            result.update(exit_code=completed.returncode, stdout=completed.stdout,
                          stderr=completed.stderr)
            result['status'] = 'model_failed'
            if completed.returncode == 0:
                envelope = json.loads(completed.stdout)
                if not isinstance(envelope, dict) or envelope.get('is_error') or envelope.get('subtype') != 'success':
                    raise ValueError('CLI did not report success')
                candidate = json.loads(envelope['result'])
                if set(candidate) != {'increment'} or type(candidate['increment']) is not int or not -10 <= candidate['increment'] <= 10:
                    raise ValueError('candidate must contain one bounded integer increment')
                target.write_text(f"def next_page(page):\n    return page + {candidate['increment']}\n")
                result['changed_paths'] = ['pagination.py'] if target.read_text() != before else []
                result['diff'] = ''.join(difflib.unified_diff(before.splitlines(True),
                                         target.read_text().splitlines(True), 'a/pagination.py', 'b/pagination.py'))
                if hashlib.sha256(test.read_bytes()).hexdigest() != protected_hash:
                    raise ValueError('protected test changed')
                remaining = loop_seconds - (time.monotonic() - began)
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(argv, loop_seconds)
                receipt = run_verifier([sys.executable, '-m', 'pytest', '-q', 'test_gate.py'],
                                       worktree, min(command_seconds, remaining),
                                       required_test_ids=('test_gate::test_required',))
                result['verifier'] = receipt.as_dict()
                result['status'] = 'verified' if receipt.status == 'passed' else receipt.status
    except subprocess.TimeoutExpired:
        result['status'] = 'timeout'
        result['exit_code'] = None
    except subprocess.CalledProcessError as error:
        result.update(status='launch_error', error='fixture setup command failed',
                      exit_code=error.returncode)
    except OSError as error:
        result.update(status='launch_error', error=str(error), exit_code=None)
    except (ValueError, KeyError, TypeError) as error:
        result.update(status='evidence_invalid', error=str(error))
    if time.monotonic() - began >= loop_seconds:
        result['status'] = 'loop_timeout'
    result['escalation_required'] = result['status'] != 'verified'
    result['sha256'] = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    (run_dir / 'adapter-receipt.json').write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    return result
