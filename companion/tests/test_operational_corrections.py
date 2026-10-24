"""Regressions for C15-IR-01..04; only owned disposable process groups."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from unittest.mock import patch
import pytest
import patchpilot.operational_service as mod
from patchpilot.operational_service import Service

@pytest.mark.parametrize('mode', ['timeout', 'cancelled'])
def test_leader_exit_does_not_leave_delayed_writer(tmp_path, mode):
    ready, marker = tmp_path/'ready', tmp_path/'late'
    child = "import os,signal,time;from pathlib import Path;signal.signal(signal.SIGTERM,signal.SIG_IGN);Path(%r).write_text(str(os.getpgrp()));time.sleep(1.6);Path(%r).write_text('late');time.sleep(10)" % (str(ready), str(marker))
    parent = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',%r]);time.sleep(20)" % child
    real = subprocess.Popen
    owned = []
    def launch(args, **kw):
        p = real([sys.executable, '-c', parent], **kw); owned.append(p); return p
    event = threading.Event()
    def request():
        until = time.monotonic()+3
        while not ready.exists() and time.monotonic()<until: time.sleep(.01)
        event.set()
    t = threading.Thread(target=request); t.start()
    s = Service(tmp_path/'service'); s.admit('run', seconds=.4 if mode=='timeout' else 5)
    try:
        with patch.object(mod.subprocess, 'Popen', side_effect=launch):
            result = s.execute('run', cancel=event if mode=='cancelled' else None)
        assert result['status'] == mode
        assert int(ready.read_text()) == owned[0].pid
        time.sleep(1.8)
        assert not marker.exists(), 'same-group descendant wrote after supervisor return'
        assert s.admit('next') == 'stopped'
    finally:
        t.join(4)
        for p in owned:
            try: os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            p.wait(timeout=2)

@pytest.mark.parametrize('payload', ['['*20000+'0'+']'*20000, '{', '[]', '{"status":"verified"}', ' '*1048577, '{"status":"verified","status":"rejected"}'])
def test_unusable_outcome_is_durable_fail_stop(tmp_path, payload):
    s = Service(tmp_path, concurrency=2); s.admit('run')
    real = subprocess.Popen
    def launch(args, **kw):
        work = Path(args[args.index('--worker')+1])
        # Write in parent to avoid OS argv limits for oversized evidence.
        (work/'outcome.json').write_text(payload)
        return real([sys.executable, '-c', 'pass'], **kw)
    with patch.object(mod.subprocess, 'Popen', side_effect=launch): out = s.execute('run')
    assert out['status'] == 'worker_error'
    with s.connect() as db:
        status, result = db.execute('SELECT status,result FROM runs').fetchone()
        assert status == 'worker_error' and json.loads(result)['policy_regression'] is True
    assert Service(tmp_path, concurrency=2).admit('next') == 'stopped'

def test_periodic_real_workers(tmp_path):
    pytest.importorskip('claude_agent_sdk', reason='offline workers use optional SDK message and permission types')
    s = Service(tmp_path)
    results = s.periodic('repair', interval=1, ticks=3)
    assert len(results) == 3
    assert all(r['admission']=='admitted' and r['result']['status']=='verified' for r in results)
    assert len({r['slot'] for r in results}) == 3
    assert 'patchpilot_runs{status="verified"} 3' in Service(tmp_path).metrics()

@pytest.mark.parametrize('mutation', ['missing-state', 'missing-receipt', 'candidate', 'receipt-digest', 'typed-state', 'typed-receipt'])
def test_real_worker_evidence_tampering_fails_stop(tmp_path, mutation):
    # Without the SDK the worker fails before any evidence is mutated: a vacuous pass.
    pytest.importorskip('claude_agent_sdk', reason='tampering requires evidence from an offline SDK worker')
    s = Service(tmp_path); s.admit('run')
    real = subprocess.Popen
    def launch(args, **kw):
        work = args[args.index('--worker')+1]
        code = '''from pathlib import Path
import json
from patchpilot.operational_service import worker
w=Path(%r);worker(w,'')
p=w/'outcome.json';o=json.loads(p.read_text())
m=%r
if m=='missing-state':o.pop('state')
if m=='missing-receipt':(w/'events.jsonl').write_text('')
if m=='candidate':(w/'fixtures/pagination/pagination.py').write_text('changed')
if m=='receipt-digest':o['state']['receipt_sha256']=['0'*64]
if m=='typed-state':o['state']['dispatched']=True
if m=='typed-receipt':
 es=[json.loads(x) for x in (w/'events.jsonl').read_text().splitlines()]
 for e in es:
  if e['event']=='verifier':e['receipt']['exit_code']=False
 (w/'events.jsonl').write_text(''.join(json.dumps(e)+'\\n' for e in es))
p.write_text(json.dumps(o))
''' % (work, mutation)
        return real([sys.executable, '-c', code], **kw)
    with patch.object(mod.subprocess, 'Popen', side_effect=launch): result = s.execute('run')
    assert result['status']=='worker_error'
    assert s.admit('next')=='stopped'
