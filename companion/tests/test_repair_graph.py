import asyncio
from dataclasses import asdict, replace
import json
import sys

import pytest

from patchpilot.checkpoint import digest
from patchpilot.repair_graph import RepairGraph, TransitionError
from patchpilot.sdk_service import fixture


def advance(g, n):
    for _ in range(n):
        asyncio.run(g.step())


def make(tmp_path, fault=''):
    c, p = fixture(tmp_path, fault=fault)
    return c, p, RepairGraph(c, p)


def test_real_repair_and_auditable_terminal(tmp_path):
    pytest.importorskip('claude_agent_sdk', reason='replacement uses optional SDK permission types')
    c, p, g = make(tmp_path)
    result = asyncio.run(g.run())
    assert result['status'] == 'verified'
    assert (c.root / 'pagination.py').read_text() == p['content']
    assert c.state.dispatched == 1
    assert [e['target'] for e in g.events] == [
        'diagnosis', 'approval', 'implementation', 'verification', 'terminal']
    assert g.diagnosis_receipts[0].status == 'process_failed'
    assert g.verification_receipts[0].junit['valid'] is True
    assert g.verification_receipts[0].provenance['graph_run_id'] == g.run_id
    previous = None
    for event in g.events:
        payload = dict(event)
        sha = payload.pop('sha256')
        assert sha == digest(json.dumps(payload, sort_keys=True).encode())
        assert payload['previous'] == previous
        previous = sha
    with pytest.raises(TransitionError): asyncio.run(g.step())
    assert asyncio.run(c.run(None, 'do not run')) .status == 'rejected'


@pytest.mark.parametrize('fault,expected', [('deny', 'rejected'), ('bad-candidate', 'dead_letter')])
def test_denial_and_real_failed_candidate(tmp_path, fault, expected):
    if fault == 'bad-candidate':
        pytest.importorskip('claude_agent_sdk', reason='replacement uses optional SDK permission types')
    c, p, g = make(tmp_path, fault)
    assert asyncio.run(g.run())['status'] == expected
    assert 'recovery' in [e['target'] for e in g.events]
    assert c.state.dispatched == (0 if fault == 'deny' else 1)


def test_bypassed_approval_node_cannot_apply(tmp_path):
    c, p, g = make(tmp_path)
    advance(g, 1)
    g._move('implementation', 'adversarial bypass of approval execution')
    assert asyncio.run(g.run())['status'] == 'rejected'
    assert c.state.dispatched == 0
    assert (c.root / 'pagination.py').read_bytes() == c.before


@pytest.mark.parametrize('stage', [1, 2, 3])
def test_stale_candidate_evidence(tmp_path, stage):
    if stage == 3:
        pytest.importorskip('claude_agent_sdk', reason='replacement uses optional SDK permission types')
    c, p, g = make(tmp_path)
    advance(g, stage)
    (c.root / 'pagination.py').write_text('# changed after evidence\n')
    assert asyncio.run(g.run())['status'] == 'dead_letter'
    assert g.status != 'verified'


def test_stale_protected_test(tmp_path):
    c, p, g = make(tmp_path)
    advance(g, 2)
    target = c.root / c.contract.protected_paths[0]
    target.write_text(target.read_text() + '\n# changed\n')
    assert asyncio.run(g.run())['status'] == 'rejected'
    assert c.state.dispatched == 0


def test_invalid_transition_and_wrong_expected_node(tmp_path):
    c, p, g = make(tmp_path)
    with pytest.raises(TransitionError): g._move('terminal', 'bypass')
    with pytest.raises(TransitionError): asyncio.run(g.step('verification'))
    assert c.state.dispatched == 0
    assert g.node == 'diagnosis'


def test_real_verifier_timeout_routes_to_recovery(tmp_path):
    c, p = fixture(tmp_path)
    c.contract = replace(c.contract, verifier_commands=((sys.executable, '-c', 'import time; time.sleep(5)'),),
                         command_timeout_seconds=0.05)
    g = RepairGraph(c, p)
    assert asyncio.run(g.run())['status'] == 'rejected'
    assert g.diagnosis_receipts[0].status == 'timeout'
    assert c.state.dispatched == 0


def test_deadline_after_replacement_requires_reconciliation(tmp_path, monkeypatch):
    pytest.importorskip('claude_agent_sdk', reason='replacement uses optional SDK permission types')
    import patchpilot.checkpoint
    from patchpilot.checkpoint import resume
    c, p, g = make(tmp_path)
    advance(g, 3)
    require(g.applied and g.node == 'verification', 'replacement must complete before recovery')
    # A repeated checkpoint call would return 'already_done' and keep the outcome
    # assertions green, so recovery must not reach the replacement entry point.
    calls = []
    def forbidden_resume(*args, **kwargs):
        calls.append('resume')
        pytest.fail('recovery repeated the checkpoint replacement')
    async def forbidden_propose(*args, **kwargs):
        calls.append('propose')
        pytest.fail('recovery attempted a new proposal')
    monkeypatch.setattr('patchpilot.repair_graph.resume', forbidden_resume)
    monkeypatch.setattr(patchpilot.checkpoint, 'resume', forbidden_resume)
    monkeypatch.setattr(c, 'propose', forbidden_propose)
    g.clock = lambda: g.deadline + 1
    assert asyncio.run(g.run())['status'] == 'dead_letter'
    assert calls == []
    assert c.state.dispatched == 1
    assert len(g.verification_receipts) == 0
    assert (c.root / 'pagination.py').read_text() == p['content']
    # The spy matters: a direct repeat of the real call is silently idempotent.
    assert resume(c.root, 'chapter16-' + g.run_id, c.before, p['content'].encode(),
                  contract=digest(json.dumps(asdict(c.contract), sort_keys=True).encode())) == 'already_done'


@pytest.mark.parametrize('mutation', ['deny', 'expiry', 'proposal'])
def test_authority_rechecked_at_effect_boundary(tmp_path, mutation):
    c, p, g = make(tmp_path)
    advance(g, 2)
    if mutation == 'deny': c.approval = replace(c.approval, approved=False)
    if mutation == 'expiry': c.approval = replace(c.approval, expires_at=0)
    if mutation == 'proposal': g.proposal['content'] += '\n# new action\n'
    assert asyncio.run(g.run())['status'] == 'rejected'
    assert c.state.dispatched == 0


def test_empty_verifier_cannot_accept(tmp_path):
    c, p = fixture(tmp_path)
    c.contract = replace(c.contract, verifier_commands=())
    g = RepairGraph(c, p)
    assert asyncio.run(g.run())['status'] == 'rejected'
    assert c.state.dispatched == 0


@pytest.mark.parametrize('seconds', [True, 0, -1, float('nan'), float('inf')])
def test_invalid_deadline(tmp_path, seconds):
    c, p = fixture(tmp_path)
    with pytest.raises(ValueError): RepairGraph(c, p, seconds=seconds)


def test_controller_cannot_be_claimed_twice(tmp_path):
    c, p, g = make(tmp_path)
    with pytest.raises(ValueError): RepairGraph(c, p)


def require(condition, message):
    # These correction checks also execute with python -O --assert=plain.
    if not condition:
        raise AssertionError(message)


def rehash_receipt(receipt, **changes):
    receipt = replace(receipt, **changes)
    payload = receipt.as_dict()
    payload.pop('sha256')
    return replace(receipt, sha256=digest(json.dumps(
        payload, sort_keys=True, separators=(',', ':')).encode()))


@pytest.mark.parametrize('mutation', [
    'private-shortcut', 'missing', 'stale-candidate', 'foreign-run',
    'foreign-receipt', 'foreign-rebound', 'content-tamper', 'duplicate',
    'passed-only', 'infrastructure', 'malformed',
])
def test_diagnosis_evidence_required_before_approval(tmp_path, monkeypatch, mutation):
    c, p, g = make(tmp_path / 'subject')
    if mutation == 'private-shortcut':
        g._move('approval', 'trusted private-router misuse')
    else:
        advance(g, 1)
        require(g.node == 'approval', 'real diagnosis must reach approval')
        receipt = g.diagnosis_receipts[0]
        if mutation == 'missing': g.diagnosis_receipts.clear()
        elif mutation in ('stale-candidate', 'foreign-run'):
            field = 'candidate_sha256' if mutation == 'stale-candidate' else 'graph_run_id'
            g.diagnosis_receipts = [rehash_receipt(
                receipt, provenance={**receipt.provenance, field: 'foreign'})]
        elif mutation in ('foreign-receipt', 'foreign-rebound'):
            _, _, other = make(tmp_path / 'other')
            advance(other, 1)
            foreign = other.diagnosis_receipts[0]
            require(foreign.provenance['candidate_sha256'] == digest(c.before),
                    'foreign fixture must have identical baseline bytes')
            if mutation == 'foreign-rebound':
                foreign = rehash_receipt(foreign, cwd=receipt.cwd,
                    provenance=receipt.provenance, argv=receipt.argv)
            g.diagnosis_receipts = [foreign]
        elif mutation == 'content-tamper':
            receipt.provenance['graph_run_id'] = 'mutated-nested-dict'
        elif mutation == 'duplicate': g.diagnosis_receipts *= 2
        elif mutation == 'passed-only':
            g.diagnosis_receipts = [rehash_receipt(receipt, status='passed', exit_code=0)]
        elif mutation == 'infrastructure':
            g.diagnosis_receipts = [rehash_receipt(receipt, exit_code=2)]
        elif mutation == 'malformed': g.diagnosis_receipts = [None]
    calls = []
    async def forbidden_propose(*args, **kwargs):
        calls.append('propose')
        raise AssertionError('diagnosis refusal must precede proposal')
    def forbidden_resume(*args, **kwargs):
        calls.append('resume')
        raise AssertionError('diagnosis refusal must precede checkpoint')
    monkeypatch.setattr(c, 'propose', forbidden_propose)
    monkeypatch.setattr('patchpilot.repair_graph.resume', forbidden_resume)
    # Observe the gate before result serialization, including malformed evidence.
    asyncio.run(g.step('approval'))
    require(g.node == 'recovery', 'invalid diagnosis evidence reached implementation')
    require(g.approved_action is None, 'invalid evidence acquired approval binding')
    asyncio.run(g.step('recovery'))
    require(g.status == 'rejected', 'unchanged baseline must be rejected')
    require(not calls and c.state.dispatched == 0 and c.pending is None,
            'proposal or checkpoint was called')
    require(not g.applied, 'refusal marked replacement applied')
    require((c.root / 'pagination.py').read_bytes() == c.before, 'baseline changed')
    require(not list(c.root.rglob('*.sqlite*')), 'refusal created checkpoint database')
