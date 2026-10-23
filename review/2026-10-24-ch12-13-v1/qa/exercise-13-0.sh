set -e
uv run --frozen python examples/chapter_13_demo.py
uv run --frozen pytest -o addopts= tests/test_isolated_work.py tests/test_ch12_13_review.py -q
