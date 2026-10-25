"""Offline worksheet exercise. No model transport, no general YAML runtime loader."""
import argparse
import asyncio
from dataclasses import fields
from datetime import datetime
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile
import yaml
from patchpilot.contract import TaskContract
from patchpilot.context import ContextItem, ContextCompiler
from patchpilot.provenance import SourceTrust, Authority
from patchpilot.checkpoint import resume, RecoveryBlocked
from patchpilot.verifier import run_verifier, VerificationReceipt
from patchpilot.repair_graph import RepairGraph, EDGES, TransitionError
from patchpilot.sdk_service import fixture

HERE = Path(__file__).resolve().parent
COMPANION = HERE.parents[1]

def check(condition, message):
    if not condition:
        raise RuntimeError(message)

def rejected(call, exception):
    try:
        call()
    except exception as error:
        return str(error)
    raise RuntimeError('expected rejection did not occur')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    def save(name, value):
        (out / name).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    sources = list((COMPANION / 'src/patchpilot').glob('*.py'))
    sources += [COMPANION / 'examples' / f'chapter_{n}_demo.py' for n in ('10','11','12')]
    sources += list((COMPANION / 'fixtures/pagination').rglob('*.py'))
    def hashes():
        return {str(p.relative_to(COMPANION)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    start = hashes()
    save('input-start.json', start)
    data = {}
    for folder in ('templates', 'filled'):
        for path in sorted((HERE / folder).glob('*.yaml')):
            value = yaml.safe_load(path.read_text())
            check(value['design_only'] is True, 'worksheet boundary missing')
            if folder == 'filled': data[path.stem] = value['inputs']
    check(len(data) == 6, 'six filled artifact types required')
    results = {'yaml_files_parsed': 12, 'synthetic': True, 'live_model_calls': 0}
    with tempfile.TemporaryDirectory(prefix='appendix-a-') as directory:
        root = Path(directory)
        path = root / 'contract.json'
        contract = data['loop-contract']
        path.write_text(json.dumps(contract))
        loaded = TaskContract.from_json(path)
        check(set(contract) <= {f.name for f in fields(TaskContract)}, 'contract field drift')
        for key, value in [('max_iterations', True), ('design_only', True)]:
            path.write_text(json.dumps({**contract, key: value}))
            results['contract-reject-' + key] = rejected(lambda: TaskContract.from_json(path), ValueError)
        results['contract-objective'] = loaded.objective
        inp = data['context-manifest']
        raw = dict(inp['item'])
        raw['observed_at'] = datetime.fromisoformat(raw['observed_at'])
        raw['trust'] = SourceTrust(raw['trust'])
        raw['authority'] = Authority(raw['authority'])
        compiler = ContextCompiler()
        def compile_item(item):
            return compiler.compile([ContextItem(**item)], budget=inp['budget'], scope=inp['scope'], now=datetime.fromisoformat(inp['now']))
        manifest = compile_item(raw).manifest()
        included = manifest['included']
        check(isinstance(included, list) and len(included) == 1, 'context not selected')
        save('context-manifest.json', manifest)
        bad = compile_item({**raw, 'source_revision': ''}).manifest()
        excluded = bad['excluded']
        if not isinstance(excluded, list) or not excluded:
            raise RuntimeError('missing exclusion record')
        check(excluded[0]['reason'] == 'missing-source-revision', 'missing revision admitted')
        save('context-rejected.json', bad)
        checkpoint = root / 'checkpoint'; checkpoint.mkdir()
        inp = data['checkpoint']; before = inp['before'].encode(); after = inp['after'].encode()
        target = checkpoint / 'pagination.py'; target.write_bytes(before)
        def apply(): return resume(checkpoint, inp['operation'], before, after, contract=inp['contract'])
        results['checkpoint-first'] = apply(); results['checkpoint-repeat'] = apply()
        check((results['checkpoint-first'], results['checkpoint-repeat']) == ('written','already_done'), 'checkpoint mismatch')
        target.write_bytes(b'diverged\n')
        results['checkpoint-divergence'] = rejected(apply, RecoveryBlocked)
        for status, code in [('passed', 0), ('failed', 1)]:
            receipt = run_verifier([sys.executable, '-c', f'raise SystemExit({code})'], root, 10,
                                   provenance={'evidence_kind': 'synthetic-process-only'})
            check(receipt.status == ('passed' if code == 0 else 'process_failed'), 'receipt status mismatch')
            check(set(receipt.as_dict()) == {f.name for f in fields(VerificationReceipt)}, 'receipt field drift')
            payload = receipt.as_dict(); digest = payload.pop('sha256')
            check(hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest() == digest, 'receipt digest mismatch')
            save('process-' + status + '.json', receipt.as_dict())
        recovery = runpy.run_path(str(COMPANION / 'examples/chapter_12_demo.py'))['recover']
        results['recovery-positive'] = recovery(**data['recovery-policy'])
        results['recovery-unknown'] = recovery(**{**data['recovery-policy'], 'outcomes': ['unknown-effect','ok']})
        check(results['recovery-positive']['status'] == 'verified-fixture', 'retry mismatch')
        check(results['recovery-unknown']['calls'] == 1 and results['recovery-unknown']['reserved_units'] == 4, 'uncertain effect retried')
        graph_input = data['graph-definition']
        check({k: set(v) for k,v in graph_input['edges'].items()} == EDGES, 'graph edge drift')
        for label, fault in [('positive',''), ('denied','deny')]:
            case = root / label; case.mkdir()
            controller, proposal = fixture(case, fault=fault)
            graph = RepairGraph(controller, proposal, seconds=graph_input['seconds'])
            if label == 'positive':
                results['graph-wrong-state'] = rejected(lambda: asyncio.run(graph.step('verification')), TransitionError)
            result = asyncio.run(graph.run())
            check(result['status'] == ('verified' if label == 'positive' else 'rejected'), 'graph outcome mismatch')
            if label == 'denied': check(controller.state.dispatched == 0, 'denial dispatched')
            save('graph-' + label + '.json', result)
            results['graph-' + label] = result['status']
    end = hashes(); save('input-end.json', end)
    results['input_drift'] = [key for key in start if start[key] != end[key]]
    save('results.json', results)
    check(not results['input_drift'], 'dependency drift during exercise; rerun required')
    print(json.dumps(results, sort_keys=True))

if __name__ == '__main__': main()
