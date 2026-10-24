"""Offline command-line service exercising full pagination through SDK types."""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from .checkpoint import digest
from .contract import TaskContract
from .sdk_controller import Approval, Controller, TOOL, action_digest


class FakeClient:
    """Synthetic SDK events, not a subprocess transport or live Claude transcript."""
    def __init__(self, controller, args, fault='', **kwargs):
        self.controller, self.args, self.fault = controller, args, fault
        self.options = kwargs['options']
        self.interrupted = False
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def query(self, prompt): self.prompt = prompt
    async def interrupt(self): self.interrupted = True
    async def receive_response(self):
        from claude_agent_sdk import SystemMessage, ResultMessage
        if self.fault == 'cancel':
            raise asyncio.CancelledError()
        yield SystemMessage('init', {'session_id': 'synthetic-session'})
        if self.fault == 'malformed':
            yield {'type': 'result', 'accepted': True}
            return
        decision = await self.options.can_use_tool(TOOL, self.args, None)
        if decision.behavior == 'allow':
            await self.controller.sdk_tool.handler(self.args)
        candidate = self.controller.state.candidate_sha256
        if self.fault == 'mismatch': candidate = '0' * 64
        yield ResultMessage(subtype='success', duration_ms=0, duration_api_ms=0,
            is_error=False, num_turns=1, session_id='synthetic-session',
            structured_output={'candidate_sha256': candidate})


def fixture(root: Path, *, fault=''):
    source = Path(__file__).resolve().parents[2] / 'fixtures/pagination'
    shutil.copytree(source, root / 'fixtures/pagination', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    # Keep the original package import path and put the actual candidate at its root.
    work = root / 'fixtures/pagination'
    after = (work / 'pagination.py').read_bytes()
    before = after.replace(b'row.tenant_id == tenant_id and ', b'')
    if before == after: raise RuntimeError('fixture mutation did not remove tenant boundary')
    (work / 'pagination.py').write_bytes(before)
    required = ('test_tenant_boundary::test_every_page_preserves_the_tenant_authorization_invariant',
                'test_tenant_boundary::test_unknown_tenant_cannot_observe_any_row')
    # The trusted launcher sanitizes pytest selection/environment, and supplies root import path.
    launcher = ('import os,sys; os.environ.pop("PAGINATION_IMPLEMENTATION",None); '
                'os.environ.pop("PYTEST_ADDOPTS",None); os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"]="1"; '
                f'sys.path.insert(0,{str(root)!r}); import pytest; '
                'raise SystemExit(pytest.main(["-q","-p","no:cacheprovider","--rootdir=tests/acceptance","tests/acceptance"]+sys.argv[1:]))')
    contract = TaskContract('Repair tenant pagination', ('pagination.py',),
        ('tests/acceptance/test_tenant_boundary.py',), ((sys.executable, '-c', launcher),),
        2, 30, 1, command_timeout_seconds=20, required_test_ids=required)
    content = before + b'\n# Deliberately still missing tenant filtering.\n' if fault == 'bad-candidate' else after
    args = {'path': 'pagination.py', 'before_sha256': digest(before), 'content': content.decode()}
    approval = Approval(action_digest(args), fault != 'deny', time.monotonic() + 30)
    return Controller(contract, work, approval), args


def demo(fault=''):
    with tempfile.TemporaryDirectory(prefix='patchpilot-ch14-') as directory:
        controller, args = fixture(Path(directory), fault=fault)
        result = asyncio.run(controller.run(lambda **kw: FakeClient(controller, args, fault, **kw),
                                            'Repair tenant pagination using the approved proposal tool.'))
        return result.as_dict(), controller.audit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fault', choices=['deny','malformed','cancel','mismatch','bad-candidate'], default='')
    parser.add_argument('--evidence', type=Path, help='new external evidence directory')
    args = parser.parse_args(argv)
    if args.evidence:
        from .cli import require_external_run_dir
        require_external_run_dir(args.evidence)
        args.evidence.mkdir(parents=True, exist_ok=False)
    result, audit = demo(args.fault)
    if args.evidence:
        (args.evidence / 'outcome.json').write_text(json.dumps(result, indent=2)+'\n')
        (args.evidence / 'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in audit))
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'verified' else 3

if __name__ == '__main__':
    raise SystemExit(main())
