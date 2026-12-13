"""Clustering: union-find over strong keys plus tier, score and master choice."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable, Mapping

from .models import (
    KIND_EMAIL,
    KIND_MOBILE,
    KIND_NAME_COMPANY,
    TIER_SAME_PERSON,
    TIER_SUSPECTED,
    Contact,
    DupGroup,
)
from .names import normalize_company, normalize_email, normalize_mobile, normalize_name, title_suffix

SCORE_MOBILE = 1.0
SCORE_EMAIL = 0.95
SCORE_NAME_COMPANY = 0.6


@dataclass(frozen=True)
class PreparedContact:
    """A Contact plus every comparison key the rules need."""

    contact: Contact
    name_key: str
    mobile_key: str
    email_key: str
    company_key: str
    title_suffix: str

    @property
    def record_id(self) -> str:
        return self.contact.record_id

    @property
    def is_title(self) -> bool:
        return bool(self.title_suffix)

    @property
    def has_strong_key(self) -> bool:
        return bool(self.mobile_key or self.email_key)

    @property
    def completeness(self) -> int:
        values = (
            self.name_key,
            self.mobile_key,
            self.email_key,
            self.company_key,
            self.contact.title,
        )
        return sum(1 for value in values if value)


@dataclass(frozen=True)
class Edge:
    """One piece of evidence that two records are the same person."""

    kind: str
    value_key: str
    score: float
    left: str
    right: str


@dataclass(frozen=True)
class GroupDraft:
    """A finished group plus the review findings found while building it."""

    group: DupGroup
    kinds: frozenset[str]
    mobile_key: str
    company_changes: tuple[tuple[str, str, str], ...]
    name_conflicts: tuple[tuple[str, str, str], ...]



def prepare(contact: Contact) -> PreparedContact:
    return PreparedContact(
        contact=contact,
        name_key=normalize_name(contact.name),
        mobile_key=normalize_mobile(contact.mobile),
        email_key=normalize_email(contact.email),
        company_key=normalize_company(contact.company_match_key),
        title_suffix=title_suffix(contact.name),
    )


class UnionFind:
    """Small disjoint-set structure; ids are record ids."""

    def __init__(self, ids: Iterable[str] = ()) -> None:
        self._parent: dict[str, str] = {}
        for record_id in ids:
            self.add(record_id)

    def add(self, record_id: str) -> None:
        self._parent.setdefault(record_id, record_id)

    def find(self, record_id: str) -> str:
        self.add(record_id)
        root = record_id
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[record_id] != root:
            parent = self._parent[record_id]
            self._parent[record_id] = root
            record_id = parent
        return root

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root == right_root:
            return
        if left_root < right_root:
            self._parent[right_root] = left_root
        else:
            self._parent[left_root] = right_root


def pick_master(members: Iterable[PreparedContact]) -> str:
    """Choose the record that should become the surviving contact.

    Most complete fields first, then a real name over a form of address, then a
    usable mobile number, then the most recently updated record. The record id
    breaks the last tie so the choice is stable between runs.
    """
    def key(item: PreparedContact) -> tuple:
        return (
            item.completeness,
            0 if item.is_title else 1,
            1 if item.mobile_key else 0,
            item.contact.updated_at,
            item.record_id,
        )

    ordered = sorted(members, key=key)
    return ordered[-1].record_id



def _primary_edge(cluster_edges: list[Edge], kinds: frozenset[str]) -> Edge:
    for kind in (KIND_MOBILE, KIND_EMAIL, KIND_NAME_COMPANY):
        if kind in kinds:
            return min((edge for edge in cluster_edges if edge.kind == kind), key=lambda edge: edge.value_key)
    raise ValueError("cluster has no edges")



def build_groups(
    prepared: Mapping[str, PreparedContact],
    edges: Iterable[Edge],
) -> list[GroupDraft]:
    """Turn the evidence edges into scored, tiered duplicate groups."""
    edges = list(edges)
    union = UnionFind(sorted(prepared))
    for edge in edges:
        union.union(edge.left, edge.right)

    buckets: dict[str, list[str]] = defaultdict(list)
    for record_id in sorted(prepared):
        buckets[union.find(record_id)].append(record_id)

    drafts: list[GroupDraft] = []
    multi = [ids for ids in buckets.values() if len(ids) > 1]
    multi.sort(key=lambda ids: min(ids))
    for index, ids in enumerate(multi, start=1):
        members = sorted(ids)
        root = union.find(members[0])
        cluster_edges = [edge for edge in edges if union.find(edge.left) == root]
        kinds = frozenset(edge.kind for edge in cluster_edges)
        # Weakest link wins: a group is only as strong as its weakest evidence.
        score = min(edge.score for edge in cluster_edges)
        tier = TIER_SAME_PERSON if kinds & {KIND_MOBILE, KIND_EMAIL} else TIER_SUSPECTED
        primary = _primary_edge(cluster_edges, kinds)
        master_id = pick_master(prepared[record_id] for record_id in members)
        master = prepared[master_id]
        group = DupGroup(
            group_id=f"G{index:03d}",
            tier=tier,
            score=score,
            reason=f"{primary.kind}:{primary.value_key}",
            members=tuple(members),
            suggested_master=master_id,
            kind=primary.kind,
            requires_manual=tier == TIER_SUSPECTED,
        )
        mobile_edges = [edge for edge in cluster_edges if edge.kind == KIND_MOBILE]
        mobile_key = min(edge.value_key for edge in mobile_edges) if mobile_edges else ""
        company_changes: tuple[tuple[str, str, str], ...] = ()
        name_conflicts: tuple[tuple[str, str, str], ...] = ()
        companies = {prepared[record_id].company_key for record_id in members if prepared[record_id].company_key}
        if mobile_key and master.company_key and len(companies) > 1:
            company_changes = tuple(
                (record_id, prepared[record_id].company_key, master.company_key)
                for record_id in members
                if prepared[record_id].company_key and prepared[record_id].company_key != master.company_key
            )
        names = {prepared[record_id].name_key for record_id in members if prepared[record_id].name_key}
        if mobile_key and len(names) > 1:
            name_conflicts = tuple(
                (record_id, prepared[record_id].contact.name, master.contact.name)
                for record_id in members
                if prepared[record_id].name_key != master.name_key
            )
        drafts.append(
            GroupDraft(
                group=group,
                kinds=kinds,
                mobile_key=mobile_key,
                company_changes=company_changes,
                name_conflicts=name_conflicts,
            )
        )
    return drafts


__all__ = [
    "Edge",
    "GroupDraft",
    "PreparedContact",
    "SCORE_EMAIL",
    "SCORE_MOBILE",
    "SCORE_NAME_COMPANY",
    "UnionFind",
    "build_groups",
    "pick_master",
    "prepare",
]
