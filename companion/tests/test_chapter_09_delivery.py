"""Exercise the literal reader demo, including exact JUnit test identity."""
import json
from pathlib import Path
import subprocess
import sys


def test_chapter_09_demo_accepts_reconciled_candidate():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, str(root / 'examples/chapter_09_demo.py')], cwd=root, capture_output=True, text=True, timeout=40)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report['required_tests_passed'] is True
    assert report['negative_exit'] == 1
    assert report['child_exit'] == 72
    assert report['recovery'] == 'reconciled'
    assert report['repeat'] == 'already_done'
