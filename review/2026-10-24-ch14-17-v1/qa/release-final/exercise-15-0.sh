set -e
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m \
  patchpilot.operational_service --root "$TMPDIR"/patchpilot-ch15-reader
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m pytest \
  -o addopts= -p no:cacheprovider tests/test_operational_service.py -q
