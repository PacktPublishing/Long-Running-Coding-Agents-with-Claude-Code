"""Offline F01/F02 regressions. CLI children explicitly run normally and with -O."""
from pathlib import Path
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent

class CorrectionTests(unittest.TestCase):
    def check_cli(self, change, expected):
        for flags in ([], ['-O']):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp)/'pack'
                shutil.copytree(HERE/'worked', dest)
                docs = {p.stem:json.loads(p.read_text()) for p in dest.glob('*.json')}
                for d in docs.values():d['evidence_class']='operator-draft'
                change(docs)
                for name,d in docs.items():(dest/(name+'.json')).write_text(json.dumps(d))
                r = subprocess.run([sys.executable,*flags,str(HERE/'validate.py'),str(dest)],cwd=tmp,capture_output=True,text=True,timeout=10)
                self.assertEqual(r.returncode,expected,r.stderr)
                result=json.loads(r.stdout)
                self.assertIs(result['authority_granted'],False)
                self.assertIs(result['valid'],expected==0)
                self.assertEqual(r.stderr,'')
                if expected==2:self.assertTrue(result['error'])

    def test_numeric_contract(self):
        for field in ('provider_cost','infrastructure_cost','human_minutes'):
            for value,expected in [(10**400,2),(int(sys.float_info.max)+1,2),(-10**400,2),(True,2),(False,2),(-0.5,2),(float('nan'),2),(float('inf'),2),(float('-inf'),2),(0,0),(1.25,0),(sys.float_info.max,0),(int(sys.float_info.max),0)]:
                with self.subTest(field=field,value=repr(value)):
                    self.check_cli(lambda ds:ds['portfolio-scorecard']['costs'].update({field:value,'evidence':'synthetic test only'}),expected)

    def test_backup_contract(self):
        charter=json.loads((HERE/'worked/governance-charter.json').read_text())
        for right in charter['decision_backups']:
            primary=charter['exception']['owner'] if right=='exception_owner' else charter[right]
            for value in (primary,'unknown',[],{},True,None):
                with self.subTest(right=right,value=value):
                    self.check_cli(lambda ds:ds['governance-charter']['decision_backups'].update({right:value}),2)
            self.check_cli(lambda ds:ds['governance-charter']['decision_backups'].pop(right),2)
        self.check_cli(lambda ds:ds['governance-charter']['decision_backups'].update(promotion_owner='tool_owner'),2)

    def test_absence_proposal(self):
        self.check_cli(lambda ds:None,0)
        for field,value in [('stop_delegate','incident_owner'),('reconciliation_delegate','loop_owner'),('restart_decider','incident_backup'),('absent_owner','unknown'),('status','accepted'),('evidence','fake drill')]:
            self.check_cli(lambda ds:ds['governance-charter']['absence_handover'].update({field:value}),2)
        def restart_absent(ds):
            ds['governance-charter']['absence_handover'].update(absent_owner='policy_owner',stop_delegate='incident_owner',reconciliation_delegate='incident_owner',restart_decider='release_owner')
        self.check_cli(restart_absent,0)
        self.check_cli(lambda ds:ds['governance-charter'].pop('absence_handover'),2)
        self.check_cli(lambda ds:ds['governance-charter'].pop('decision_backups'),2)
        self.check_cli(lambda ds:[d.update(schema_version=1) for d in ds.values()],2)

if __name__=='__main__':unittest.main(verbosity=2)
