set -e
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m \
  patchpilot.repair_graph --root "$TMPDIR"/patchpilot-ch16-reader
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m pytest \
  -o addopts= -p no:cacheprovider tests/test_repair_graph.py -q
