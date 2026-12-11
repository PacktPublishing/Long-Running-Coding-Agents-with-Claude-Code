"""Installed SDK types + synthetic client; no live backend."""
import asyncio
from dataclasses import replace
from pathlib import Path
import pytest

pytest.importorskip('claude_agent_sdk')
from claude_agent_sdk import ResultMessage, SystemMessage
from patchpilot.sdk_controller import TOOL, action_digest
from patchpilot.sdk_service import FakeClient, fixture, demo

@pytest.mark.parametrize('fault,status', [('', 'verified'), ('deny','rejected'),
    ('malformed','invalid_event'),('cancel','cancelled'),('mismatch','invalid_event'),
    ('bad-candidate','verification_failed')])
def test_full_pagination(fault,status):
    result, audit = demo(fault)
    assert result['status'] == status
    if fault in ('deny','malformed','cancel'):
        assert result['state']['dispatched'] == 0
        assert not any(e['event'] == 'verifier' for e in audit)
    if not fault:
        assert result['state']['receipt_sha256']
        assert audit[-1]['receipt']['junit']['valid'] is True

@pytest.mark.parametrize('mutation', ['path','before','extra','boolean','expired','replay','evidence','hardlink'])
def test_rejected_request_never_dispatches(tmp_path,mutation):
    c,a = fixture(tmp_path)
    if mutation == 'path': a['path'] = 'tests/acceptance/test_tenant_boundary.py'
    if mutation == 'before': a['before_sha256'] = '0'*64
    if mutation == 'extra': a['accepted'] = True
    if mutation == 'boolean': c.approval = replace(c.approval,approved=1)
    if mutation == 'expired': c.approval = replace(c.approval,expires_at=0)
    if mutation == 'replay':
        asyncio.run(c.propose(a))
    if mutation == 'evidence': (c.root/c.contract.protected_paths[0]).write_text('forged')
    if mutation == 'hardlink': (c.root/'alias.py').hardlink_to(c.root/'pagination.py')
    n = c.state.dispatched
    result = asyncio.run(c.propose(a))
    assert result['is_error'] is True
    assert c.state.dispatched == n
    assert (c.root/'pagination.py').read_bytes() == c.before

@pytest.mark.parametrize('event', [[], {}, None, 42, 'verified'])
def test_malformed_events(tmp_path,event):
    c,a = fixture(tmp_path)
    class Client(FakeClient):
        async def receive_response(self): yield event
    result=asyncio.run(c.run(lambda **kw: Client(c,a,**kw),'test'))
    assert result.status == 'invalid_event'
    assert c.state.dispatched == 0

@pytest.mark.parametrize('fault',['missing','duplicate','wrong-session','forged-report','error'])
def test_terminal_boundary(tmp_path,fault):
    c,a=fixture(tmp_path)
    class Client(FakeClient):
        async def receive_response(self):
            yield SystemMessage('init',{'session_id':'s'})
            await c.propose(a)
            result=ResultMessage('success',0,0,False,1,'s',structured_output={'candidate_sha256':c.state.candidate_sha256})
            if fault=='missing': return
            if fault=='wrong-session': result.session_id='other'
            if fault=='forged-report': result.structured_output={'accepted':True,'report':{'status':'passed'}}
            if fault=='error': result.is_error=1
            yield result
            if fault=='duplicate': yield result
    result=asyncio.run(c.run(lambda **kw: Client(c,a,**kw),'test'))
    assert result.status=='invalid_event'
    assert not c.state.receipt_sha256
    assert (c.root/'pagination.py').read_bytes()==c.before

def test_sdk_options_contract(tmp_path):
    c,a=fixture(tmp_path)
    options=c.options()
    assert options.tools == [] and options.allowed_tools == []
    assert options.setting_sources == [] and options.strict_mcp_config
    assert options.can_use_tool == c.permission
    assert options.mcp_servers['patchpilot']['type']=='sdk'
    assert options.output_format['schema']['additionalProperties'] is False
    # Installed SDK decorator returns the callable tool, no model execution.
    assert asyncio.run(c.sdk_tool.handler(a))['content']

def test_cancellation_interrupts_and_preserves_candidate(tmp_path):
    c,a=fixture(tmp_path)
    client=None
    def factory(**kw):
        nonlocal client
        client=FakeClient(c,a,'cancel',**kw)
        return client
    assert asyncio.run(c.run(factory,'test')).status=='cancelled'
    assert client.interrupted
    assert (c.root/'pagination.py').read_bytes()==c.before

@pytest.mark.parametrize('fault', ['', 'deny', 'malformed', 'cancel', 'mismatch', 'bad-candidate'])
def test_single_use_preserves_returned_outcome(tmp_path, fault):
    from copy import deepcopy
    c, a = fixture(tmp_path, fault=fault)
    first = asyncio.run(c.run(lambda **kw: FakeClient(c, a, fault, **kw), 'first'))
    saved = first.as_dict()
    internal = deepcopy((c.pending, c.audit, c.denied, c.before, c.protected))
    files = {str(p.relative_to(c.root)): p.read_bytes() for p in c.root.rglob('*') if p.is_file()}
    def forbidden(*args, **kwargs):
        pytest.fail('repeat run touched clock, options, client, application or verifier')
    c.clock = forbidden
    c.options = forbidden
    second = asyncio.run(c.run(forbidden, 'second'))
    assert second.status == 'rejected'
    assert second.reason == 'controller is single-use; construct a fresh controller'
    assert first.as_dict() == saved
    assert (c.pending, c.audit, c.denied, c.before, c.protected) == internal
    assert {str(p.relative_to(c.root)): p.read_bytes() for p in c.root.rglob('*') if p.is_file()} == files


@pytest.mark.parametrize('route', ['run', 'handler'])
def test_empty_verifiers_preflight(tmp_path, monkeypatch, route):
    import patchpilot.sdk_controller as sc
    c, a = fixture(tmp_path)
    c.contract = replace(c.contract, verifier_commands=())
    files = {str(p.relative_to(c.root)): p.read_bytes() for p in c.root.rglob('*') if p.is_file()}
    def forbidden(*args, **kwargs):
        pytest.fail('invalid configuration reached client, application or verifier')
    monkeypatch.setattr(sc, 'resume', forbidden)
    monkeypatch.setattr(sc, 'run_verifier', forbidden)
    if route == 'run':
        c.options = forbidden
        result = asyncio.run(c.run(forbidden, 'test'))
        assert result.status == 'verification_failed'
        assert result.reason == 'no verifier configured'
        assert c.state.event_count == 0 and c.audit == []
    else:
        c.options()
        assert asyncio.run(c.sdk_tool.handler(a))['is_error'] is True
    assert c.pending is None and c.state.dispatched == 0
    assert c.state.receipt_sha256 == []
    assert {str(p.relative_to(c.root)): p.read_bytes() for p in c.root.rglob('*') if p.is_file()} == files


@pytest.mark.parametrize('expiry', [float('inf'), float('-inf'), float('nan'), True, False, '100', None])
@pytest.mark.parametrize('route', ['run', 'handler'])
def test_invalid_expiry_rejected_without_effect(tmp_path, expiry, route):
    c, a = fixture(tmp_path)
    c.clock = lambda: 0.0
    c.approval = replace(c.approval, expires_at=expiry)
    if route == 'run':
        result = asyncio.run(c.run(lambda **kw: FakeClient(c, a, **kw), 'test'))
        assert result.status == 'rejected'
    else:
        c.options()
        assert asyncio.run(c.sdk_tool.handler(a))['is_error'] is True
    assert c.state.dispatched == 0 and c.pending is None
    assert not c.state.receipt_sha256
    assert (c.root / 'pagination.py').read_bytes() == c.before


def test_midstream_deadline(tmp_path):
    c,a=fixture(tmp_path)
    c.contract=replace(c.contract,max_elapsed_seconds=0.01)
    class Client(FakeClient):
        async def receive_response(self):
            await asyncio.sleep(1)
            yield None
    assert asyncio.run(c.run(lambda **kw:Client(c,a,**kw),'test')).status=='timeout'
    assert c.state.dispatched==0


def test_denied_tool_reaches_mcp_wire_as_is_error(tmp_path):
    # In-process MCP tools/call through the SDK server; no model or API call.
    c, a = fixture(tmp_path)
    a['before_sha256'] = '0' * 64
    server = c.options().mcp_servers['patchpilot']['instance']
    entry = server._request_handlers['tools/call']
    params = entry.params_type.model_validate({'name': 'propose_patch', 'arguments': a})
    result = asyncio.run(entry.handler(None, params))
    assert result.model_dump(by_alias=True)['isError'] is True
    assert c.state.dispatched == 0 and c.pending is None
    assert (c.root / 'pagination.py').read_bytes() == c.before
