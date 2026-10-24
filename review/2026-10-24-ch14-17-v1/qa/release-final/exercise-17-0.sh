set -e
uv run --frozen --with claude-agent-sdk==0.2.163 python examples/chapter17/validate.py examples/chapter17/templates
uv run --frozen --with claude-agent-sdk==0.2.163 python examples/chapter17/validate.py examples/chapter17/worked
uv run --frozen --with claude-agent-sdk==0.2.163 python examples/chapter17/test_validate.py
