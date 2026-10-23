"""Regression for independent finding F08-1: exact JSON boolean authority."""
import sys
import pytest
from patchpilot.hook_adapter import essential_process

@pytest.mark.parametrize('payload', ['{"allowed":1}', '{"allowed":1.0}', '{"allowed":false}', '{"allowed":"true"}', '{"allowed":true,"extra":0}', '{}'])
def test_essential_gate_rejects_nonboolean_authority(payload):
    with pytest.raises(ValueError):
        essential_process([sys.executable, '-c', 'print(' + repr(payload) + ')'])

def test_essential_gate_accepts_exact_true():
    essential_process([sys.executable, '-c', 'print(\'{"allowed":true}\')'])
