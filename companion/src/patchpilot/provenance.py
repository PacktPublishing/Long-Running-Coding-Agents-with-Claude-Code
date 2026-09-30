"""Shared provenance labels, supplied by ingestion, not source authentication."""
from enum import IntEnum, StrEnum


class SourceTrust(StrEnum):
    UNTRUSTED = "untrusted"
    REPOSITORY = "repository-controlled"
    TRUSTED = "trusted"


class Authority(IntEnum):
    ADVISORY = 1
    DERIVED = 2
    PRIMARY = 3


TRUST_ORDER = {SourceTrust.UNTRUSTED: 0, SourceTrust.REPOSITORY: 1, SourceTrust.TRUSTED: 2}
# Untrusted input cannot assert derived or primary evidential authority.
ALLOWED_AUTHORITY = {
    SourceTrust.UNTRUSTED: frozenset({Authority.ADVISORY}),
    SourceTrust.REPOSITORY: frozenset(Authority),
    SourceTrust.TRUSTED: frozenset(Authority),
}


def provenance_rank(trust: SourceTrust, authority: Authority) -> tuple[int, int]:
    """Trust first; evidential authority can only break a tie within that tier."""
    return TRUST_ORDER[trust], int(authority)
