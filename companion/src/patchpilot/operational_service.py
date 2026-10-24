"""Chapter 15 local process supervisor. Synthetic SDK input, real controller.

Trusted local account only. SQLite state survives restart; running rows require
manual reconciliation after supervisor death. No automatic stale-lease release.
"""
from __future__ import annotations
import argparse
import asyncio
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import threading
import time


_SYSTEM_POPEN = subprocess.Popen


def group_exists(pgid):
    # macOS can return EPERM rather than ESRCH for an empty former group.
    # Inspect group membership before classifying that race as disappearance.
    with _SYSTEM_POPEN(['/bin/ps', '-axo', 'pgid='], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True) as check:
        output, _ = check.communicate(timeout=2)
        if check.returncode: raise OSError('cannot inspect owned group')
    return str(pgid) in output.split()


def stop_group(proc):
    """Escalate the owned group independently of whether its leader exited.

    Signal delivery is not proof of absence (zombies and uninterruptible tasks
    can remain). Never claim group death; retain the workspace for reconciliation.
    """
    def send(sig):
        try:
            os.killpg(proc.pid, sig)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            if not group_exists(proc.pid): return False
            raise
    if send(signal.SIGTERM):
        until = time.monotonic() + 0.5
        while time.monotonic() < until:
            proc.poll()  # reap leader, but do not use its exit as group completion
            if not group_exists(proc.pid): break
            time.sleep(0.01)
        send(signal.SIGKILL)
    proc.wait(timeout=2)


def bounded_text(path, limit=1_048_576):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit: raise ValueError('oversized evidence')
    return raw.decode('utf-8')


def strict_json(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result: raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    def constant(value): raise ValueError('nonfinite JSON')
    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def validate_outcome(work):
    """Bind trusted local exports, not authenticate a potentially hostile account."""
    from hashlib import sha256
    import tempfile
    from .verifier import validate_junit
    from .sdk_controller import TOOL
    def require(ok):
        if not ok: raise ValueError('worker evidence contract mismatch')
    def digest(value): return sha256(value).hexdigest()
    def is_hash(value):
        return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)
    out = strict_json(bounded_text(work/'outcome.json'))
    require(type(out) is dict and set(out)=={'status','reason','state','evidence_kind'})
    require(type(out['status']) is str and out['status'] in ('verified','rejected','verification_failed','invalid_event','cancelled','timeout','transport_error'))
    require(type(out['reason']) is str and bool(out['reason']))
    require(out['evidence_kind']=='offline-client-double')
    state = out['state']
    require(type(state) is dict and set(state)=={'session_id','event_count','dispatched','candidate_sha256','receipt_sha256'})
    require(state['session_id'] is None or (type(state['session_id']) is str and bool(state['session_id'])))
    require(type(state['event_count']) is int and 0 <= state['event_count'] <= 257)
    require(type(state['dispatched']) is int and state['dispatched'] in (0,1))
    require(state['candidate_sha256'] is None or is_hash(state['candidate_sha256']))
    require(type(state['receipt_sha256']) is list and all(is_hash(x) for x in state['receipt_sha256']))
    events = [strict_json(line) for line in bounded_text(work/'events.jsonl').splitlines()]
    receipts = []
    for event in events:
        require(type(event) is dict)
        if event.get('event') == 'permission':
            require(set(event)=={'event','allowed','tool'} and type(event['allowed']) is bool and event['tool']==TOOL)
        else:
            require(set(event)=={'event','receipt'} and event['event']=='verifier')
            receipts.append(event['receipt'])
    fixture = work/'fixtures/pagination'
    source = Path(__file__).resolve().parents[2]/'fixtures/pagination'
    protected = 'tests/acceptance/test_tenant_boundary.py'
    require((fixture/protected).read_bytes()==(source/protected).read_bytes())
    required = ['test_tenant_boundary::test_every_page_preserves_the_tenant_authorization_invariant',
                'test_tenant_boundary::test_unknown_tenant_cannot_observe_any_row']
    require(len(receipts)==len(state['receipt_sha256']))
    for receipt, identity in zip(receipts, state['receipt_sha256']):
        require(type(receipt) is dict and set(receipt)=={'argv','cwd','started_at','ended_at','stdout','stderr','exit_code','status','junit','provenance','sha256'})
        require(all(type(receipt[k]) is str for k in ('cwd','started_at','ended_at','stdout','stderr','status','sha256')))
        require(type(receipt['argv']) is list and bool(receipt['argv']) and all(type(x) is str for x in receipt['argv']))
        require(receipt['exit_code'] is None or type(receipt['exit_code']) is int)
        require(type(receipt['junit']) is dict and type(receipt['provenance']) is dict)
        require(receipt['cwd']==str(fixture.resolve()))
        launcher = ('import os,sys; os.environ.pop("PAGINATION_IMPLEMENTATION",None); '
                    'os.environ.pop("PYTEST_ADDOPTS",None); os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"]="1"; '
                    f'sys.path.insert(0,{str(work)!r}); import pytest; '
                    'raise SystemExit(pytest.main(["-q","-p","no:cacheprovider","--rootdir=tests/acceptance","tests/acceptance"]+sys.argv[1:]))')
        argv = receipt['argv']
        require(len(argv)==6 and argv[:3]==[sys.executable,'-c',launcher]
                and argv[3].startswith('--junitxml=') and argv[4:]==['-o','junit_family=xunit2'])
        require(receipt['provenance']=={'candidate_sha256':state['candidate_sha256']})
        payload = {k:v for k,v in receipt.items() if k!='sha256'}
        require(receipt['sha256']==identity==digest(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()))
        if out['status']=='verified':
            require(receipt['exit_code']==0 and receipt['status']=='passed')
            junit = receipt['junit']
            require(junit.get('required') is True and junit.get('valid') is True and type(junit.get('xml')) is str)
            require(type(junit.get('passed_ids')) is list and all(type(x) is str for x in junit['passed_ids']))
            with tempfile.TemporaryDirectory(prefix='patchpilot-evidence-') as directory:
                report = Path(directory)/'report.xml'; report.write_text(junit['xml'])
                checked = validate_junit(report, required)
            require(checked==junit)
    if out['status']=='rejected':
        # The shipped worker's rejection is the explicit denied-approval path.
        require(state['dispatched']==0 and state['candidate_sha256'] is None and not receipts)
        require(len(events)==1 and events[0].get('event')=='permission' and events[0]['allowed'] is False)
    if out['status']=='verified':
        require(state['session_id'] is not None and state['event_count']>=2 and state['dispatched']==1)
        require(len(receipts)==1 and is_hash(state['candidate_sha256']))
        require(digest((fixture/'pagination.py').read_bytes())==state['candidate_sha256'])
        require(len(events)==3 and all(e['allowed'] is True for e in events[:2]))
    return out


class Service:
    def __init__(self, root: Path, *, concurrency=1, run_budget=8):
        if type(concurrency) is not int or concurrency < 1 or type(run_budget) is not int or run_budget < 1:
            raise ValueError('positive integer limits required')
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / 'service.sqlite'
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS config
                (id INTEGER PRIMARY KEY CHECK(id=1), concurrency INTEGER, budget INTEGER, stopped INTEGER);
                CREATE TABLE IF NOT EXISTS runs
                (slot TEXT PRIMARY KEY, status TEXT, expected TEXT, fault TEXT, seconds REAL,
                 created REAL, finished REAL, result TEXT);''')
            db.execute('INSERT OR IGNORE INTO config VALUES (1,?,?,0)', (concurrency, run_budget))
            old = db.execute('SELECT concurrency,budget FROM config').fetchone()
            if old != (concurrency, run_budget):
                raise ValueError('persisted limits differ; use a new service root')

    def connect(self):
        return sqlite3.connect(self.db, timeout=5)

    def admit(self, slot: str, *, expected='verified', fault='', seconds: float = 15):
        if not isinstance(slot, str) or not slot or len(slot)>64 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in slot):
            raise ValueError('unsafe slot')
        if expected not in ('verified', 'rejected') or fault not in ('', 'deny', 'bad-candidate', 'regression', 'stall'):
            raise ValueError('invalid trusted run specification')
        if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError('finite positive deadline required')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            cap, budget, stopped = db.execute('SELECT concurrency,budget,stopped FROM config').fetchone()
            if db.execute('SELECT 1 FROM runs WHERE slot=?', (slot,)).fetchone(): return 'duplicate'
            if stopped: return 'stopped'
            if db.execute('SELECT count(*) FROM runs').fetchone()[0] >= budget: return 'budget'
            if db.execute("SELECT count(*) FROM runs WHERE status='running'").fetchone()[0] >= cap: return 'busy'
            db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,NULL,NULL)',
                       (slot, 'running', expected, fault, seconds, time.time()))
        return 'admitted'

    def tick(self, schedule: str, epoch: int, interval: int, **spec):
        if type(epoch) is not int or epoch < 0 or type(interval) is not int or interval <= 0:
            raise ValueError('integer schedule times required')
        return f'{schedule}-{epoch // interval}', self.admit(f'{schedule}-{epoch // interval}', **spec)

    def periodic(self, schedule: str, *, interval: int = 60, ticks: int = 3, **spec):
        """Finite serial wall-clock timer: skip missed slots, never catch up/retry.

        Each wake attempts only the current bucket. Busy is dropped. Duplicate
        buckets are not executed again. Terminal failures latch admission stop.
        """
        if type(interval) is not int or interval <= 0 or type(ticks) is not int or not 1 <= ticks <= 100:
            raise ValueError('positive interval and 1..100 ticks required')
        records = []
        for index in range(ticks):
            slot, decision = self.tick(schedule, int(time.time()), interval, **spec)
            record = {'slot': slot, 'admission': decision}
            if decision == 'admitted': record['result'] = self.execute(slot)
            records.append(record)
            if decision in ('stopped', 'budget'): break
            if index + 1 < ticks:
                # Compute after completion: no backlog when execution missed slots.
                now = time.time()
                time.sleep(max(0, (int(now)//interval + 1)*interval - now))
        return records

    def execute(self, slot: str, *, cancel: threading.Event | None = None):
        # Claim the admitted row exactly once. A crash after this write is ambiguous.
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT expected,fault,seconds,result FROM runs WHERE slot=? AND status='running'", (slot,)).fetchone()
            if row is None or row[3] is not None: raise ValueError('run unavailable or already claimed')
            db.execute("UPDATE runs SET result='claimed' WHERE slot=?", (slot,))
        expected, fault, seconds, _ = row
        work = self.root / slot
        result: dict = {'status': 'worker_error', 'reason': 'worker did not produce a usable result'}
        started = time.monotonic()
        proc = None
        try:
            work.mkdir(exist_ok=False)
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
            # Absolute source path makes worker imports independent of fixture cwd.
            env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1])
            with (work/'worker.log').open('wb') as log:
                proc = subprocess.Popen([sys.executable, '-m', 'patchpilot.operational_service',
                    '--worker', str(work), '--fault', fault], env=env, stdout=log,
                    stderr=subprocess.STDOUT, start_new_session=True)
                while proc.poll() is None:
                    why = 'cancelled' if cancel is not None and cancel.is_set() else 'timeout' if time.monotonic()-started >= seconds else None
                    if why:
                        stop_group(proc)
                        result = {'status': why, 'reason': 'owned group termination policy completed; reconcile workspace before reuse'}
                        break
                    time.sleep(0.02)
                else:
                    if proc.returncode == 0:
                        result = validate_outcome(work)
        except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError):
            result = {'status': 'worker_error', 'reason': 'local execution or evidence failure; reconcile workspace'}
        finally:
            if proc is not None:
                try:
                    # Clean remaining owned members even after normal leader exit.
                    stop_group(proc)
                except (OSError, subprocess.SubprocessError):
                    result = {'status': 'worker_error', 'reason': 'group cleanup uncertain; reconcile processes and workspace'}
        mismatch = result['status'] != expected
        result['policy_regression'] = mismatch
        result['elapsed_seconds'] = time.monotonic()-started
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('UPDATE runs SET status=?,finished=?,result=? WHERE slot=?',
                       (result['status'],time.time(),json.dumps(result),slot))
            if mismatch: db.execute('UPDATE config SET stopped=1 WHERE id=1')
        return result

    def metrics(self):
        with self.connect() as db:
            rows = db.execute('SELECT status,count(*) FROM runs GROUP BY status').fetchall()
            stopped = db.execute('SELECT stopped FROM config').fetchone()[0]
        lines = ['# TYPE patchpilot_runs gauge']
        lines += [f'patchpilot_runs{{status="{status}"}} {count}' for status,count in rows]
        lines += ['# TYPE patchpilot_admission_stopped gauge', f'patchpilot_admission_stopped {stopped}']
        return '\n'.join(lines)+'\n'


def worker(work: Path, fault: str):
    from .sdk_service import fixture, FakeClient
    controller, args = fixture(work, fault='deny' if fault in ('deny','regression') else fault)
    if fault == 'regression':
        # Deliberate policy mutation: denied authority is now allowed.
        controller.approval = replace(controller.approval, approved=True)
    if fault == 'stall': time.sleep(60)
    outcome = asyncio.run(controller.run(lambda **kw: FakeClient(controller,args,**kw), 'Repair tenant pagination.'))
    (work/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in controller.audit))
    (work/'outcome.json').write_text(json.dumps(outcome.as_dict(),indent=2)+'\n')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',type=Path)
    parser.add_argument('--fault',default='')
    parser.add_argument('--root',type=Path)
    parser.add_argument('--periodic',type=int,metavar='TICKS',help='finite recurring timer, 1..100 wakes')
    parser.add_argument('--interval',type=int,default=60)
    args=parser.parse_args(argv)
    if args.worker:
        worker(args.worker,args.fault); return 0
    if args.root is None: parser.error('--root is required')
    service=Service(args.root)
    if args.periodic is not None:
        records = service.periodic('pagination', interval=args.interval, ticks=args.periodic)
        for record in records: print(json.dumps(record), flush=True)
        print(service.metrics(), end='')
        return 0 if all(r['admission']=='admitted' and r['result']['status']=='verified' for r in records) else 3
    for slot, expected, fault in [('scheduled-0','verified',''),('canary-baseline','rejected','deny'),('canary-regression','rejected','regression')]:
        if slot == 'scheduled-0':
            slot, admission = service.tick('pagination', int(time.time()), 60, expected=expected, fault=fault)
        else:
            admission=service.admit(slot,expected=expected,fault=fault)
        if admission != 'admitted': raise RuntimeError(admission)
        result=service.execute(slot)
        print(json.dumps({'slot':slot,**result}),flush=True)
        required = 'verified' if fault in ('','regression') else 'rejected'
        if result['status'] != required or result['policy_regression'] != (fault=='regression'):
            raise RuntimeError('unexpected demo decision')
    if service.admit('after-stop') != 'stopped': raise RuntimeError('canary did not stop admission')
    print(service.metrics(),end='')
    return 0

if __name__=='__main__': raise SystemExit(main())
