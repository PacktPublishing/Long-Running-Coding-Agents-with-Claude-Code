"""Exercise verifier limits locally without invoking a model."""
from pathlib import Path
import argparse
import json
import sys
from patchpilot.cli import claim_fresh_run_dir
from patchpilot.verifier import run_verifier


def run(root: Path) -> dict:
    claim_fresh_run_dir(root)
    results = {}
    for name, code, required in [
        ('early-exit-required', 'import os; os._exit(0)\n', ('test_gate::test_required',)),
        ('early-exit-process-only', 'import os; os._exit(0)\n', ()),
        ('unrelated-skip', 'import pytest\ndef test_required(): pass\n@pytest.mark.skip(reason="platform")\ndef test_other(): pass\n', ('test_gate::test_required',)),
    ]:
        case = root / name
        case.mkdir()
        (case / 'test_gate.py').write_text(code)
        receipt = run_verifier([sys.executable, '-m', 'pytest', '-q', str(case / 'test_gate.py')], case, 10,
                               required_test_ids=required)
        results[name] = {'status': receipt.status, 'exit_code': receipt.exit_code}
        (case / 'receipt.json').write_text(json.dumps(receipt.as_dict(), indent=2))
    (root / 'results.json').write_text(json.dumps(results, indent=2))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-dir', required=True, type=Path)
    print(json.dumps(run(parser.parse_args().run_dir), indent=2))
