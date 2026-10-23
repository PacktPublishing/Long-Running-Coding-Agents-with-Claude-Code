"""Immutable acceptance boundary: contracts protect this directory from edits."""

import os

from fixtures.pagination.models import AuditEvent

if os.environ.get("PAGINATION_IMPLEMENTATION") == "offset-baseline":
    from fixtures.pagination.offset_baseline import list_events
elif os.environ.get("PAGINATION_IMPLEMENTATION") == "tenant-offset":
    from fixtures.pagination.tenant_offset_baseline import list_events
else:
    from fixtures.pagination.pagination import list_events


ROWS = [
    AuditEvent(1, "red", "red-one"),
    AuditEvent(2, "blue", "blue-secret"),
    AuditEvent(3, "red", "red-two"),
    AuditEvent(4, "blue", "blue-secret-two"),
    AuditEvent(5, "red", "red-three"),
]


def test_every_page_preserves_the_tenant_authorization_invariant() -> None:
    first = list_events(ROWS, tenant_id="red", limit=2)
    second = list_events(ROWS, tenant_id="red", after_id=first[-1].event_id, limit=2)

    assert [event.message for event in first + second] == [
        "red-one", "red-two", "red-three"
    ]
    assert all(event.tenant_id == "red" for event in first + second)


def test_unknown_tenant_cannot_observe_any_row() -> None:
    assert list_events(ROWS, tenant_id="green", limit=10) == []


def test_cursor_continuation_is_stable_under_concurrent_insert() -> None:
    first = list_events(ROWS, tenant_id="red", limit=2)
    changed = [AuditEvent(0, "red", "late-arrival"), *ROWS]
    second = list_events(changed, tenant_id="red", after_id=first[-1].event_id, limit=2)
    assert [row.event_id for row in first + second] == [1, 3, 5]


def test_cursor_continuation_is_stable_under_concurrent_delete() -> None:
    first = list_events(ROWS, tenant_id="red", limit=2)
    changed = [row for row in ROWS if row.event_id != 1]
    second = list_events(changed, tenant_id="red", after_id=first[-1].event_id, limit=2)
    assert [row.event_id for row in first + second] == [1, 3, 5]
