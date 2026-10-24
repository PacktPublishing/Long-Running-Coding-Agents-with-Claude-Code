set -e
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m \
  patchpilot.operational_service --root "$TMPDIR"/patchpilot-ch15-periodic \
  --periodic 3 --interval 1
