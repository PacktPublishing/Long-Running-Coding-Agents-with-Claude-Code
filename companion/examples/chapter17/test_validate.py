"""Offline schema and semantic mutation tests. No runtime/model invocation."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from validate import validate

HERE=Path(__file__).resolve().parent

class PackTests(unittest.TestCase):
    def test_shipped_packs(self):
        for kind in ('templates','worked'):
            result=validate(HERE/kind)
            self.assertFalse(result['authority_granted'])
            self.assertEqual(result['tasks'],10)
            self.assertTrue(all(v is None for v in result['ratios'].values()))

    def mutate(self, filename, change):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'pack';shutil.copytree(HERE/'worked',dest)
            p=dest/(filename+'.json');d=json.loads(p.read_text());change(d);p.write_text(json.dumps(d))
            with self.assertRaises((ValueError,TypeError,KeyError)):
                validate(dest)

    def test_mutations(self):
        cases=[
            ('ownership-map',lambda d:d['domains'][0].update(accountable='absent')),
            ('ownership-map',lambda d:d['domains'].pop()),
            ('ownership-map',lambda d:d.update(assignments_confirmed=1)),
            ('governance-charter',lambda d:d.update(promotion_owner=d['proposal_owner'])),
            ('governance-charter',lambda d:d.update(loop_id='wrong-loop')),
            ('governance-charter',lambda d:d['exception'].update(scope='one action')),
            ('governance-charter',lambda d:d.update(state='PRODUCTION')),
            ('portfolio-scorecard',lambda d:d.update(decision='PROMOTE')),
            ('portfolio-scorecard',lambda d:d['metrics'][0].update(numerator=1)),
            ('portfolio-scorecard',lambda d:d['metrics'][0].update(numerator=True,denominator=2,evidence='fixture')),
            ('portfolio-scorecard',lambda d:d['metrics'][0].update(numerator=3,denominator=2,evidence='fixture')),
            ('portfolio-scorecard',lambda d:d['metrics'][0].update(numerator=-1,denominator=2,evidence='fixture')),
            ('portfolio-scorecard',lambda d:d['costs'].update(provider_cost=1)),
            ('adoption-backlog',lambda d:d['tasks'][0].update(depends_on=['D10'])),
            ('adoption-backlog',lambda d:d['tasks'][0].update(depends_on=['missing'])),
            ('adoption-backlog',lambda d:d['tasks'][0].update(approver=d['tasks'][0]['owner'])),
            ('adoption-backlog',lambda d:d['tasks'][0].update(end_day=31)),
            ('adoption-backlog',lambda d:d['tasks'][0].update(status='done')),
            ('adoption-backlog',lambda d:d['tasks'][0].update(owner='unknown')),
        ]
        for filename,mutation in cases:
            with self.subTest(filename=filename,mutation=cases.index((filename,mutation))):self.mutate(filename,mutation)

    def test_operator_zero_denominator(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'pack';shutil.copytree(HERE/'worked',dest)
            for p in dest.glob('*.json'):
                d=json.loads(p.read_text());d['evidence_class']='operator-draft'
                if d['document']=='portfolio-scorecard':d['metrics'][0].update(numerator=0,denominator=0)
                p.write_text(json.dumps(d))
            self.assertIsNone(validate(dest)['ratios']['correctness'])

    def test_cli_rejects_duplicate_key(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'pack';shutil.copytree(HERE/'worked',dest)
            p=dest/'ownership-map.json';p.write_text(p.read_text().replace('"schema_version": 2','"schema_version": 2, "schema_version": 2'))
            r=subprocess.run([sys.executable,str(HERE/'validate.py'),str(dest)],capture_output=True,text=True,timeout=10)
            self.assertEqual(r.returncode,2);self.assertIn('duplicate JSON key',r.stdout)

    def test_cli_missing_pack(self):
        with tempfile.TemporaryDirectory() as temp:
            r=subprocess.run([sys.executable,str(HERE/'validate.py'),temp],capture_output=True,text=True,timeout=10)
            self.assertEqual(r.returncode,2);self.assertFalse(json.loads(r.stdout)['authority_granted'])

if __name__=='__main__':unittest.main(verbosity=2)
