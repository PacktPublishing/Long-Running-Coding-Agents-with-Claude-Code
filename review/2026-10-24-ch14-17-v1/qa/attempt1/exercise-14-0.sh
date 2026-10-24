set -e
PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m patchpilot.sdk_service
PYTHONPATH=src uv run --frozen --with claude-agent-sdk==0.2.163 python -m pytest -o addopts= -p no:cacheprovider \
  tests/test_sdk_controller.py -q
