"""Value objects shared by the contact de-duplication rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator

TIER_SAME_PERSON = "same_person"
TIER_SUSPECTED = "suspected"

KIND_MOBILE = "mobile"
KIND_EMAIL = "email"
KIND_NAME_COMPANY = "name_company"

CODE_NAME_IS_TITLE = "NAME_IS_TITLE"
CODE_SHARED_PHONE = "SHARED_PHONE"
CODE_CONTACT_NAME_CONFLICT = "CONTACT_NAME_CONFLICT"
CODE_CONTACT_COMPANY_CHANGED = "CONTACT_COMPANY_CHANGED"

WARNING_CODES = (
    CODE_NAME_IS_TITLE,
    CODE_SHARED_PHONE,
    CODE_CONTACT_NAME_CONFLICT,
    CODE_CONTACT_COMPANY_CHANGED,
)

# Every code in this set is a duplicate signal that a reviewer must look at.
DUPLICATE_CODES = frozenset(WARNING_CODES)


@dataclass(frozen=True)
class Contact:
    """One cleaned contact record as it arrives from the cleaning step."""

    record_id: str
    name: str = ""
    mobile: str = ""
    email: str = ""
    company_match_key: str = ""
    title: str = ""
    updated_at: str = ""
    origin: str = "file"


@dataclass(frozen=True)
class Issue:
    """A single import_issue warning attached to one record."""

    code: str
    record_id: str
    detail: str

    def as_row(self) -> dict[str, Any]:
        return {"row_type": "issue", "code": self.code, "record_id": self.record_id, "detail": self.detail}


@dataclass(frozen=True)
class DupGroup:
    """A duplicate group written to import_issue for human review."""

    group_id: str
    tier: str
    score: float
    reason: str
    members: tuple[str, ...]
    suggested_master: str
    kind: str = KIND_MOBILE
    requires_manual: bool = False

    def as_row(self) -> dict[str, Any]:
        return {
            "row_type": "group",
            "group_id": self.group_id,
            "tier": self.tier,
            "score": round(self.score, 2),
            "reason": self.reason,
            "kind": self.kind,
            "member_ids": list(self.members),
            "suggested_master": self.suggested_master,
            "requires_manual": self.requires_manual,
        }


@dataclass
class DedupResult:
    """Groups, warnings and counters produced by one de-duplication run."""

    groups: list[DupGroup] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    def __iter__(self) -> Iterator[Any]:
        # Allows: groups, issues, summary = find_contact_duplicates(...)
        yield self.groups
        yield self.issues
        yield self.summary

    def issue_codes(self) -> list[str]:
        return [issue.code for issue in self.issues]

    def groups_for(self, record_id: str) -> list[DupGroup]:
        return [group for group in self.groups if record_id in group.members]
