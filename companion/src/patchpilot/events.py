from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping


class EventStore:
    def __init__(self, run_dir: str | Path) -> None:
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = self.run_dir / "events.jsonl"
        self.final_state_path = self.run_dir / "final-state.json"

    def append(self, event: Mapping[str, Any]) -> None:
        line = json.dumps(dict(event), sort_keys=True, separators=(",", ":")) + "\n"
        with self.events_path.open("a", encoding="utf-8") as stream:
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())

    def write_final_state(self, state: Mapping[str, Any]) -> None:
        temporary = self.final_state_path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(dict(state), sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(temporary, self.final_state_path)
