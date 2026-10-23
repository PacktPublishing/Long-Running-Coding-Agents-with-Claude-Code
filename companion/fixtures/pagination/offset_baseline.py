"""Explicitly insecure/inefficient offset baseline retained for comparison."""

from __future__ import annotations

from collections.abc import Sequence

from .models import AuditEvent


def list_events(
    rows: Sequence[AuditEvent], *, tenant_id: str, after_id: int | None = None,
    limit: int = 2,
) -> list[AuditEvent]:
    """VULNERABLE: globally offset rows and never enforce tenant authorization."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    offset = 0 if after_id is None else after_id
    # A deep page scans/discards earlier rows, and the result can expose other tenants.
    return sorted(rows, key=lambda row: row.event_id)[offset:offset + limit]
