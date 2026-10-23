"""Active tenant-safe keyset pagination implementation."""

from __future__ import annotations

from collections.abc import Sequence

from .models import AuditEvent


def list_events(
    rows: Sequence[AuditEvent], *, tenant_id: str, after_id: int | None = None,
    limit: int = 2,
) -> list[AuditEvent]:
    """Page by stable event ID after applying the tenant authorization boundary."""
    if after_id is not None and after_id < 0:
        raise ValueError("after_id must be non-negative")
    if limit <= 0:
        raise ValueError("limit must be positive")
    cursor = -1 if after_id is None else after_id
    authorized = (
        row for row in rows
        if row.tenant_id == tenant_id and row.event_id > cursor
    )
    return sorted(authorized, key=lambda row: row.event_id)[:limit]
