set -e
PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m patchpilot.sdk_service \
  --evidence /Volumes/SANDISK SSD/Thomas/Hermes/workspace/loop-review-20261023/chapter14-17-review-v1/tmp/patchpilot-ch14-reader-run
