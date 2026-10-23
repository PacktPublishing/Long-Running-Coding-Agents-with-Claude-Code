"""Entry point for offline recorded payloads. Do not install as a Claude hook.

Run from companion/: uv run --frozen --offline python hooks/recorded_hook.py
The actual parser/controller lives in patchpilot.hook_adapter.
"""
from patchpilot.hook_adapter import main

if __name__ == "__main__":
    raise SystemExit(main())
