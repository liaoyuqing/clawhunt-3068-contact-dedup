"""Contact de-duplication rules for the member-space cleaning pipeline.

Public entry point: find_contact_duplicates(new_records, existing_provider).
The function returns a DedupResult that exposes .groups, .issues and .summary
and also unpacks into that order for callers that prefer a tuple.
"""

from .models import (
    CODE_CONTACT_COMPANY_CHANGED,
    CODE_CONTACT_NAME_CONFLICT,
    CODE_NAME_IS_TITLE,
    CODE_SHARED_PHONE,
    KIND_EMAIL,
    KIND_MOBILE,
    KIND_NAME_COMPANY,
    TIER_SAME_PERSON,
    TIER_SUSPECTED,
    Contact,
    DedupResult,
    DupGroup,
    Issue,
)
from .rules import find_contact_duplicates

__all__ = [
    "CODE_CONTACT_COMPANY_CHANGED",
    "CODE_CONTACT_NAME_CONFLICT",
    "CODE_NAME_IS_TITLE",
    "CODE_SHARED_PHONE",
    "KIND_EMAIL",
    "KIND_MOBILE",
    "KIND_NAME_COMPANY",
    "TIER_SAME_PERSON",
    "TIER_SUSPECTED",
    "Contact",
    "DedupResult",
    "DupGroup",
    "Issue",
    "find_contact_duplicates",
]
__version__ = "1.0.0"
