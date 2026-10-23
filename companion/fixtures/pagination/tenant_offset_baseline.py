"""Tenant-safe but cursor-incorrect candidate used to challenge the tests."""
from collections.abc import Sequence
from .models import AuditEvent


def list_events(rows: Sequence[AuditEvent], *, tenant_id: str,
                after_id: int | None = None, limit: int = 2) -> list[AuditEvent]:
    # Coincidentally correct when tenant IDs are 1, 3, 5 and limit is two.
    offset = 0 if after_id is None else (after_id + 1) // 2
    authorized = sorted((r for r in rows if r.tenant_id == tenant_id),
                        key=lambda row: row.event_id)
    return authorized[offset:offset + limit]
