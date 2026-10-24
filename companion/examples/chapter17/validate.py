"""Validate a Chapter 17 document pack. Never grants runtime authority.

The executable schema is the exact-key/type contract below. Standard library only.
Evidence locators are nonempty strings, not authenticated or fetched resources.
"""
from pathlib import Path
import argparse
import json
import math
import sys

FILES = ['ownership-map', 'governance-charter', 'portfolio-scorecard', 'adoption-backlog']
COMMON = {'schema_version', 'loop_id', 'evidence_class', 'document'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def keys(value, required, label):
    require(type(value) is dict and set(value) == set(required), label + ': wrong fields')


def strings(value, label):
    require(type(value) is list and all(text(x) for x in value), label + ': string list required')


def unique(rows, field, label):
    require(type(rows) is list and bool(rows), label + ': nonempty list required')
    values = [r[field] for r in rows]
    require(all(text(v) for v in values) and len(set(values)) == len(values), label + ': duplicate or empty identity')
    return set(values)


def load(path):
    def pairs(items):
        d = {}
        for k, v in items:
            require(k not in d, 'duplicate JSON key: ' + k)
            d[k] = v
        return d
    def constant(value):
        raise ValueError('nonfinite JSON: ' + value)
    return json.loads(path.read_text(), object_pairs_hook=pairs, parse_constant=constant)


def validate(directory):
    directory = Path(directory)
    o, c, s, b = docs = [load(directory / (name + '.json')) for name in FILES]
    extras = [
        {'assignments_confirmed','roles','domains'},
        {'state','execution_route','allowed_scope','forbidden_effects','proposal_owner','promotion_owner','stop_owner','restart_owner','reconciliation_owner','decision_backups','absence_handover','forums','stop_triggers','exception','production_prerequisites'},
        {'decision','population','period','metrics','unresolved_risks','costs','candidates'},
        {'tasks'}]
    for name, d, extra in zip(FILES, docs, extras):
        keys(d, COMMON | extra, name)
        require(type(d['schema_version']) is int and d['schema_version'] == 2, 'schema version')
        require(d['document'] == name, 'document discriminator')
        require(text(d['loop_id']), 'loop identity required')
        require(d['evidence_class'] in ('template','synthetic-worked-example','operator-draft'), 'evidence class')
        require((d['loop_id'],d['evidence_class']) == (o['loop_id'],o['evidence_class']), 'cross-file identity mismatch')
    require(type(o['assignments_confirmed']) is bool, 'exact Boolean assignments flag')
    require(type(o['roles']) is list, 'roles list')
    for r in o['roles']:
        keys(r, {'id','assignment'}, 'role')
        require(text(r['assignment']), 'assignment description')
    roles = unique(o['roles'], 'id', 'roles')
    def owner(value):
        require(type(value) is str and value in roles, 'unresolved owner: ' + str(value))
    require(type(o['domains']) is list, 'domains list')
    for d in o['domains']:
        keys(d, {'domain','accountable','responsible','backup','decision'}, 'domain')
        for k in ('accountable','responsible','backup'): owner(d[k])
        require(d['backup'] != d['accountable'], 'backup must differ from accountable role')
        require(text(d['decision']), 'domain decision')
    require(unique(o['domains'],'domain','domains') == {'goals','context','tools','verifiers','memory','policy'}, 'six required ownership domains')
    for k in ('proposal_owner','promotion_owner','stop_owner','restart_owner'): owner(c[k])
    require(c['proposal_owner'] != c['promotion_owner'], 'proposal/promotion conflict')
    require(c['state'] in ('HOLD','REHEARSAL','PROPOSED-PILOT'), 'unsupported charter authority')
    for k in ('execution_route','allowed_scope'): require(text(c[k]), k)
    for k in ('forbidden_effects','stop_triggers'):
        strings(c[k],k); require(bool(c[k]), k + ' empty')
    require(type(c['forums']) is list and bool(c['forums']), 'forums')
    for f in c['forums']:
        keys(f, {'name','cadence','owner','output'}, 'forum'); owner(f['owner'])
        require(all(text(v) for v in f.values()), 'forum fields')
    e=c['exception']; keys(e,{'owner','scope','expires','compensating_control','evidence'},'exception');owner(e['owner'])
    require(all(text(v) for v in e.values()), 'exception fields')
    owner(c['reconciliation_owner'])
    rights = {k:c[k] for k in ('proposal_owner','promotion_owner','stop_owner','restart_owner','reconciliation_owner')}
    rights['exception_owner'] = e['owner']
    backups = c['decision_backups']
    keys(backups, rights, 'decision backups')
    for right, primary in rights.items():
        owner(backups[right])
        require(backups[right] != primary, 'decision backup must differ from primary: ' + right)
    require(not ({rights['proposal_owner'], backups['proposal_owner']} &
                 {rights['promotion_owner'], backups['promotion_owner']}), 'proposal/promotion backup conflict')
    h = c['absence_handover']
    keys(h, {'absent_owner','stop_delegate','reconciliation_delegate','restart_decider','status','evidence'}, 'absence handover')
    owner(h['absent_owner'])
    require(h['absent_owner'] in rights.values(), 'absent role must own a decision right')
    for field, right in (('stop_delegate','stop_owner'), ('reconciliation_delegate','reconciliation_owner'), ('restart_decider','restart_owner')):
        owner(h[field])
        expected = backups[right] if rights[right] == h['absent_owner'] else rights[right]
        require(h[field] == expected and h[field] != h['absent_owner'], 'handover role mismatch: ' + field)
    require(h['restart_decider'] not in (h['stop_delegate'], h['reconciliation_delegate']), 'handover restart separation')
    require(h['status'] == 'proposed' and h['evidence'] is None, 'handover is a proposal, not observed acceptance')
    if e['scope'] != 'NONE':
        require(e['expires'] != 'UNSET' and e['evidence'] != 'UNSET', 'exception expiry/evidence required')
    require(type(c['production_prerequisites']) is list, 'prerequisite list')
    for p in c['production_prerequisites']:
        keys(p, {'id','status','owner','evidence'},'prerequisite');owner(p['owner'])
        require(p['status'] in ('open','demonstrated'), 'prerequisite status')
        require(p['evidence'] is None or text(p['evidence']), 'prerequisite evidence type')
        require(p['status'] != 'demonstrated' or text(p['evidence']), 'demonstrated prerequisite needs evidence')
    unique(c['production_prerequisites'],'id','prerequisites')
    require(s['decision'] in ('HOLD','RETIRE','REHEARSE','PROPOSE-PILOT'), 'unsupported promotion decision')
    require(text(s['population']) and text(s['period']), 'measurement scope')
    require(type(s['metrics']) is list, 'metric list')
    ratios={}
    for m in s['metrics']:
        keys(m,{'name','definition','denominator_population','numerator','denominator','evidence'},'metric')
        require(text(m['definition']) and text(m['denominator_population']), 'metric definition')
        n,d=m['numerator'],m['denominator']
        require((n is None and d is None) or (type(n) is int and type(d) is int and 0 <= n <= d), 'invalid metric counts')
        require(m['evidence'] is None or text(m['evidence']), 'metric evidence type')
        if d is not None and d > 0: require(text(m['evidence']), 'measured metric needs evidence')
        ratios[m['name']] = None if d in (None,0) else n/d
    require(unique(s['metrics'],'name','metrics') == {'correctness','intervention','recovery','canary_conformance'}, 'metric identities')
    require(type(s['unresolved_risks']) is list,'risk list')
    for r in s['unresolved_risks']:
        keys(r,{'id','description','owner','disposition','evidence'},'risk');owner(r['owner'])
        require(text(r['id']) and text(r['description']) and r['disposition'] in ('hold','mitigate','accepted'), 'risk fields')
        require(r['evidence'] is None or text(r['evidence']), 'risk evidence type')
        if r['disposition']=='accepted': require(text(r['evidence']), 'accepted risk needs evidence')
    cost=s['costs'];keys(cost,{'currency','provider_cost','infrastructure_cost','human_minutes','evidence'},'costs')
    require(text(cost['currency']), 'currency')
    measured=False
    for k in ('provider_cost','infrastructure_cost','human_minutes'):
        v=cost[k]
        # Compare before conversion: math.isfinite(10**400) raises OverflowError.
        # This is a representation ceiling, not a business spending limit.
        require(v is None or (type(v) in (int,float) and 0 <= v <= sys.float_info.max and math.isfinite(v)),
                'cost quantity must be null or a nonnegative finite number <= sys.float_info.max')
        measured = measured or v is not None
    require(cost['evidence'] is None or text(cost['evidence']), 'cost evidence type')
    if measured: require(text(cost['evidence']), 'measured cost needs evidence')
    require(type(s['candidates']) is list, 'candidate list')
    for x in s['candidates']:
        keys(x,{'id','reversibility','verifier','data_scope','owner','decision'},'candidate');owner(x['owner'])
        require(all(text(v) for v in x.values()),'candidate fields')
        require(x['decision'] in ('hold','rehearse','retire'), 'candidate decision')
    unique(s['candidates'],'id','candidates')
    require(type(b['tasks']) is list, 'task list')
    for t in b['tasks']:
        keys(t,{'id','start_day','end_day','owner','approver','depends_on','title','acceptance','rollback_or_hold','status','evidence'},'task')
        owner(t['owner']);owner(t['approver']);require(t['owner'] != t['approver'], 'task self-approval')
        require(type(t['start_day']) is int and type(t['end_day']) is int and 1<=t['start_day']<=t['end_day']<=30,'task window')
        strings(t['depends_on'],'dependencies');require(len(set(t['depends_on']))==len(t['depends_on']), 'duplicate dependency')
        require(all(text(t[k]) for k in ('title','acceptance','rollback_or_hold')), 'task completion/hold contract')
        require(t['status'] in ('planned','active','blocked','done'), 'task status')
        require(t['evidence'] is None or text(t['evidence']), 'task evidence type')
        if t['status']=='done': require(text(t['evidence']), 'done task needs evidence')
    ids=unique(b['tasks'],'id','tasks');tasks={t['id']:t for t in b['tasks']}
    visiting=set();visited=set()
    def visit(i):
        require(i not in visiting,'task dependency cycle');
        if i in visited:return
        visiting.add(i)
        for dep in tasks[i]['depends_on']:
            require(dep in ids,'missing task dependency');visit(dep)
            require(tasks[dep]['end_day']<=tasks[i]['end_day'],'dependency completes after dependent deadline')
            if tasks[i]['status']=='done':require(tasks[dep]['status']=='done','done task has unfinished dependency')
        visiting.remove(i);visited.add(i)
    for i in ids:visit(i)
    if o['evidence_class'] in ('template','synthetic-worked-example'):
        require(not o['assignments_confirmed'], 'teaching pack cannot confirm assignments')
        require(c['state']=='HOLD' and s['decision']=='HOLD', 'teaching pack must remain HOLD')
        require(all(t['status']=='planned' and t['evidence'] is None for t in b['tasks']), 'teaching task is not observed completion')
        require(all(m['numerator'] is None and m['denominator'] is None for m in s['metrics']), 'teaching metrics must remain unmeasured')
    if c['state']=='PROPOSED-PILOT' or s['decision']=='PROPOSE-PILOT':
        require(o['assignments_confirmed'], 'pilot proposal requires confirmed owners')
        require(all(p['status']=='demonstrated' for p in c['production_prerequisites']), 'pilot prerequisites open')
        require(all(r['disposition']!='hold' for r in s['unresolved_risks']), 'held risk blocks pilot proposal')
    return {'valid':True,'loop_id':o['loop_id'],'evidence_class':o['evidence_class'],'authority_granted':False,'ratios':ratios,'tasks':len(ids)}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('directory',type=Path);args=parser.parse_args()
    try:
        print(json.dumps(validate(args.directory),sort_keys=True));return 0
    except (OSError,ValueError,TypeError,KeyError,RecursionError,OverflowError) as exc:
        print(json.dumps({'valid':False,'authority_granted':False,'error':str(exc)}));return 2


if __name__=='__main__':
    raise SystemExit(main())
