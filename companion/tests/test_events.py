import json

from patchpilot.events import EventStore


def test_event_store_appends_json_lines_and_writes_final_state(tmp_path) -> None:
    store = EventStore(tmp_path / "run")
    store.append({"type": "started", "sequence": 1})
    store.append({"type": "finished", "sequence": 2})
    store.write_final_state({"status": "verified"})

    lines = store.events_path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["type"] for line in lines] == ["started", "finished"]
    assert json.loads(store.final_state_path.read_text(encoding="utf-8")) == {"status": "verified"}


def test_new_store_instance_does_not_truncate_existing_events(tmp_path) -> None:
    EventStore(tmp_path).append({"sequence": 1})
    EventStore(tmp_path).append({"sequence": 2})
    assert len((tmp_path / "events.jsonl").read_text().splitlines()) == 2
