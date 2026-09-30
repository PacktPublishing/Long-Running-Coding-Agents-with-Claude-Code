"""Immutable acceptance boundary: contracts protect this directory from edits."""

import os

from fixtures.pagination.pagination import AuditEvent

if os.environ.get("PAGINATION_IMPLEMENTATION") == "offset-baseline":
    from fixtures.pagination.offset_baseline import list_events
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
