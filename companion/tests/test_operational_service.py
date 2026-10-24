import threading
from concurrent.futures import ThreadPoolExecutor
import pytest
pytest.importorskip('claude_agent_sdk')
from patchpilot.operational_service import Service


def test_schedule_and_duplicate(tmp_path):
    s=Service(tmp_path)
    assert s.tick('daily',120,60)==('daily-2','admitted')
    assert s.tick('daily',121,60)==('daily-2','duplicate')
    assert s.admit('other')=='busy'
    result=s.execute('daily-2')
    assert result['status']=='verified'
    assert result['state']['receipt_sha256']
    assert (tmp_path/'daily-2/fixtures/pagination/.patchpilot').exists() or (tmp_path/'daily-2/outcome.json').exists()
    with pytest.raises(ValueError): s.execute('daily-2')


def test_atomic_concurrent_admission(tmp_path):
    s=Service(tmp_path,concurrency=2)
    barrier=threading.Barrier(8)
    def enter(i):
        barrier.wait(); return s.admit(f'run-{i}')
    with ThreadPoolExecutor(max_workers=8) as pool: results=list(pool.map(enter,range(8)))
    assert results.count('admitted')==2
    assert results.count('busy')==6


def test_canary_policy_regression(tmp_path):
    s=Service(tmp_path)
    assert s.admit('baseline',expected='rejected',fault='deny')=='admitted'
    assert s.execute('baseline')['status']=='rejected'
    assert s.admit('mutant',expected='rejected',fault='regression')=='admitted'
    out=s.execute('mutant')
    assert out['status']=='verified' and out['policy_regression'] is True
    assert s.admit('next')=='stopped'
    assert Service(tmp_path).admit('restart')=='stopped'
    assert 'patchpilot_admission_stopped 1' in s.metrics()


def test_budget(tmp_path):
    s=Service(tmp_path,run_budget=1)
    assert s.admit('first')=='admitted'
    assert s.execute('first')['status']=='verified'
    assert s.admit('second')=='budget'


@pytest.mark.parametrize('cancelled',[False,True])
def test_process_stop(tmp_path,cancelled):
    s=Service(tmp_path)
    event=threading.Event()
    if cancelled: event.set()
    assert s.admit('stalled',fault='stall',seconds=.2)=='admitted'
    out=s.execute('stalled',cancel=event)
    assert out['status']==('cancelled' if cancelled else 'timeout')
    assert out['elapsed_seconds']<4
    assert s.admit('next')=='stopped'


def test_real_bad_candidate(tmp_path):
    s=Service(tmp_path)
    assert s.admit('bad',fault='bad-candidate')=='admitted'
    assert s.execute('bad')['status']=='verification_failed'
    assert s.admit('next')=='stopped'


@pytest.mark.parametrize('slot',['../escape','','a/b','a'*65])
def test_unsafe_slot(tmp_path,slot):
    with pytest.raises(ValueError): Service(tmp_path).admit(slot)


@pytest.mark.parametrize('seconds',[True,0,-1,float('nan'),float('inf')])
def test_invalid_budget(tmp_path,seconds):
    with pytest.raises(ValueError): Service(tmp_path).admit('x',seconds=seconds)


def test_restart_claim_is_not_replayed(tmp_path):
    s=Service(tmp_path)
    assert s.admit('uncertain')=='admitted'
    with s.connect() as db: db.execute("UPDATE runs SET result='claimed' WHERE slot='uncertain'")
    again=Service(tmp_path)
    with pytest.raises(ValueError): again.execute('uncertain')
    assert again.admit('new')=='busy'
