"""Protected acceptance data model, outside the candidate edit boundary."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditEvent:
    event_id: int
    tenant_id: str
    message: str
