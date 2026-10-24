set -e
PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m patchpilot.sdk_service \
  --evidence "$TMPDIR"/patchpilot-ch14-reader-run
