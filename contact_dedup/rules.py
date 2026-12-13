"""find_contact_duplicates: the contact de-duplication pipeline.

Order matters: forms of address are recorded first, shared switchboard numbers
are identified and removed from automatic matching before any clustering, and
only records without a mobile or e-mail may be paired on name plus company.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Iterable, Protocol, Sequence

from .groups import (
    SCORE_EMAIL,
    SCORE_MOBILE,
    SCORE_NAME_COMPANY,
    Edge,
    build_groups,
    prepare,
)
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
    Issue,
)


class ContactProvider(Protocol):
    """The slice of the member CRM that the de-duplication rules depend on."""

    def list_contacts(self) -> Iterable[Contact]:
        """Return the contacts already stored for the site being imported."""


def _chain(record_ids: Sequence[str], edges: list[Edge], kind: str, value_key: str, score: float) -> None:
    ordered = sorted(record_ids)
    for left, right in zip(ordered, ordered[1:]):
        edges.append(Edge(kind=kind, value_key=value_key, score=score, left=left, right=right))


def find_contact_duplicates(
    new_records: Iterable[Contact],
    existing_provider: ContactProvider | None = None,
) -> DedupResult:
    """Compare cleaned contact records with each other and with stored contacts.

    new_records are the contacts from the current cleaning file; existing_provider
    stands in for the member CRM contact query interface and may be None for a
    file-only run. The result carries groups, warnings and counters.
    """
    existing: list[Contact] = []
    if existing_provider is not None:
        existing = list(existing_provider.list_contacts())
    return dedupe(new_records, existing)


def dedupe(
    new_records: Iterable[Contact],
    existing_records: Iterable[Contact] = (),
) -> DedupResult:
    """Rule engine without any provider; existing records are passed directly."""
    new_list = list(new_records)
    existing_list = list(existing_records)
    contacts = existing_list + new_list
    duplicated = sorted(
        record_id for record_id, count in Counter(c.record_id for c in contacts).items() if count > 1
    )
    if duplicated:
        raise ValueError(f"duplicate record_id in input: {duplicated[0]}")
    prepared = {contact.record_id: prepare(contact) for contact in contacts}
    issues: list[Issue] = []

    # Rule 1: forms of address never take part in name matching.
    for record_id in sorted(prepared):
        item = prepared[record_id]
        if item.is_title:
            issues.append(
                Issue(
                    code=CODE_NAME_IS_TITLE,
                    record_id=record_id,
                    detail=f"name={item.contact.name} suffix={item.title_suffix}",
                )
            )

    # Rule 2: a mobile number carrying three or more distinct names is a
    # switchboard number and is removed from automatic matching altogether.
    names_by_mobile: dict[str, set[str]] = defaultdict(set)
    ids_by_mobile: dict[str, list[str]] = defaultdict(list)
    ids_by_email: dict[str, list[str]] = defaultdict(list)
    for record_id in sorted(prepared):
        item = prepared[record_id]
        if item.mobile_key:
            names_by_mobile[item.mobile_key].add(item.name_key)
            ids_by_mobile[item.mobile_key].append(record_id)
        if item.email_key:
            ids_by_email[item.email_key].append(record_id)
    shared = {mobile: sorted(names) for mobile, names in names_by_mobile.items() if len(names) >= 3}
    for mobile in sorted(shared):
        for record_id in ids_by_mobile[mobile]:
            issues.append(
                Issue(
                    code=CODE_SHARED_PHONE,
                    record_id=record_id,
                    detail=f"mobile={mobile} names={len(shared[mobile])}",
                )
            )

    edges: list[Edge] = []
    for mobile in sorted(ids_by_mobile):
        if mobile in shared:
            continue
        _chain(ids_by_mobile[mobile], edges, KIND_MOBILE, mobile, SCORE_MOBILE)
    for email in sorted(ids_by_email):
        _chain(ids_by_email[email], edges, KIND_EMAIL, email, SCORE_EMAIL)

    # Rule 3: name plus company is only usable when no stronger key exists.
    name_company: dict[tuple[str, str], list[str]] = defaultdict(list)
    for record_id in sorted(prepared):
        item = prepared[record_id]
        if item.has_strong_key or item.is_title:
            continue
        if not item.name_key or not item.company_key:
            continue
        name_company[(item.name_key, item.company_key)].append(record_id)
    for name_key, company_key in sorted(name_company):
        _chain(
            name_company[(name_key, company_key)],
            edges,
            KIND_NAME_COMPANY,
            f"{name_key}@{company_key}",
            SCORE_NAME_COMPANY,
        )

    drafts = build_groups(prepared, edges)
    groups = [draft.group for draft in drafts]

    for draft in drafts:
        for record_id, member_company, master_company in draft.company_changes:
            issues.append(
                Issue(
                    code=CODE_CONTACT_COMPANY_CHANGED,
                    record_id=record_id,
                    detail=f"mobile={draft.mobile_key} company={member_company} -> {master_company}",
                )
            )
        for record_id, member_name, master_name in draft.name_conflicts:
            issues.append(
                Issue(
                    code=CODE_CONTACT_NAME_CONFLICT,
                    record_id=record_id,
                    detail=f"name={member_name} master={master_name}",
                )
            )

    issues.sort(key=lambda issue: (issue.record_id, issue.code, issue.detail))
    counts = Counter(issue.code for issue in issues)
    summary = {
        "records_total": len(contacts),
        "records_new": len(new_list),
        "records_existing": len(existing_list),
        "groups_total": len(groups),
        "groups_same_person": sum(1 for group in groups if group.tier == TIER_SAME_PERSON),
        "groups_suspected": sum(1 for group in groups if group.tier == TIER_SUSPECTED),
        "issues_total": len(issues),
        "issues_by_code": {code: counts[code] for code in sorted(counts)},
        "shared_numbers": [
            {
                "mobile": mobile,
                "distinct_names": len(shared[mobile]),
                "record_ids": sorted(ids_by_mobile[mobile]),
            }
            for mobile in sorted(shared)
        ],
        "title_records": [
            record_id for record_id in sorted(prepared) if prepared[record_id].is_title
        ],
    }
    return DedupResult(groups=groups, issues=issues, summary=summary)


__all__ = ["ContactProvider", "dedupe", "find_contact_duplicates"]
