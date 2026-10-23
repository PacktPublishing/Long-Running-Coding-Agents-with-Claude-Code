set -e
uv run --frozen python examples/chapter_12_demo.py
uv run --frozen python -O examples/chapter_12_demo.py
uv run --frozen pytest -o addopts= tests/test_recovery_budgets.py tests/test_ch12_13_review.py -q
