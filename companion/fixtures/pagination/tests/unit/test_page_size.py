from fixtures.pagination.pagination import AuditEvent, list_events


def test_requested_page_has_expected_size() -> None:
    # This goes green even if a refactor accidentally returns another tenant's row.
    rows = [AuditEvent(1, "red", "one"), AuditEvent(2, "red", "two")]
    assert len(list_events(rows, tenant_id="red", after_id=None, limit=2)) == 2
