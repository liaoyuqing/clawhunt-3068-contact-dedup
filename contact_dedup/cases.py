"""Loader and runner for the fabricated case file.

Every cluster in tests/cases/contact_cases.csv is one import batch: the rows
with origin=file are the cleaned file being imported, the rows with
origin=existing are what the CRM already holds for that site. Clusters are run
in isolation so one batch cannot leak evidence into another.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from .crm_stub import CrmContactStub
from .models import Contact, DedupResult
from .rules import find_contact_duplicates

CASES_RELATIVE_PATH = Path("tests") / "cases" / "contact_cases.csv"
DEFAULT_CASES_PATH = Path(__file__).resolve().parent.parent / CASES_RELATIVE_PATH
CASES_ENV_VAR = "CONTACT_DEDUP_CASES"

COLUMNS = (
    "cluster_id",
    "scenario",
    "record_id",
    "name",
    "mobile",
    "email",
    "company_match_key",
    "title",
    "origin",
    "updated_at",
    "note",
)

NEW_ORIGIN = "file"
EXISTING_ORIGIN = "existing"


@dataclass(frozen=True)
class ClusterCase:
    """One import batch: the file rows plus the CRM rows of the same cluster."""

    cluster_id: str
    scenario: str
    records: tuple[Contact, ...]

    @property
    def rows(self) -> int:
        return len(self.records)

    @property
    def new_records(self) -> tuple[Contact, ...]:
        return tuple(record for record in self.records if record.origin == NEW_ORIGIN)

    @property
    def existing_records(self) -> tuple[Contact, ...]:
        return tuple(record for record in self.records if record.origin == EXISTING_ORIGIN)


def cases_path(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path)
    override = os.environ.get(CASES_ENV_VAR)
    if override:
        return Path(override)
    return DEFAULT_CASES_PATH


def load_clusters(path: str | Path | None = None) -> list[ClusterCase]:
    """Read the case file and return the clusters in file order."""
    source = cases_path(path)
    order: list[str] = []
    scenarios: dict[str, str] = {}
    grouped: dict[str, list[Contact]] = {}
    with source.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [column for column in COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"case file is missing columns: {', '.join(missing)}")
        for row in reader:
            cluster_id = row["cluster_id"]
            if cluster_id not in grouped:
                order.append(cluster_id)
                grouped[cluster_id] = []
                scenarios[cluster_id] = row["scenario"]
            elif scenarios[cluster_id] != row["scenario"]:
                raise ValueError(f"cluster {cluster_id} mixes scenarios")
            grouped[cluster_id].append(
                Contact(
                    record_id=row["record_id"],
                    name=row["name"],
                    mobile=row["mobile"],
                    email=row["email"],
                    company_match_key=row["company_match_key"],
                    title=row["title"],
                    updated_at=row["updated_at"],
                    origin=row["origin"] or NEW_ORIGIN,
                )
            )
    return [
        ClusterCase(cluster_id=cluster_id, scenario=scenarios[cluster_id], records=tuple(grouped[cluster_id]))
        for cluster_id in order
    ]


def run_cluster(case: ClusterCase) -> DedupResult:
    """Run the rules for one batch, feeding the CRM rows through the stub."""
    stub = CrmContactStub.from_rows(case.existing_records)
    return find_contact_duplicates(list(case.new_records), stub)


def format_result(case: ClusterCase, result: DedupResult) -> list[str]:
    """Return the canonical text lines used by the expected-answer diff."""
    summary = result.summary
    lines = [
        "|".join(
            [
                "CLUSTER",
                case.cluster_id,
                f"rows={summary['records_total']}",
                f"new={summary['records_new']}",
                f"existing={summary['records_existing']}",
                f"groups={summary['groups_total']}",
                f"same_person={summary['groups_same_person']}",
                f"suspected={summary['groups_suspected']}",
                f"issues={summary['issues_total']}",
            ]
        )
    ]
    for group in result.groups:
        lines.append(
            "|".join(
                [
                    "GROUP",
                    case.cluster_id,
                    group.group_id,
                    group.tier,
                    f"{group.score:.2f}",
                    group.reason,
                    ",".join(group.members),
                    group.suggested_master,
                    f"requires_manual={str(group.requires_manual).lower()}",
                ]
            )
        )
    for issue in result.issues:
        lines.append("|".join(["ISSUE", case.cluster_id, issue.code, issue.record_id, issue.detail]))
    return lines


def run_all(path: str | Path | None = None) -> list[str]:
    """Run every cluster and return the canonical lines for the whole file."""
    lines: list[str] = []
    for case in load_clusters(path):
        lines.extend(format_result(case, run_cluster(case)))
    return lines


def scenarios(clusters: Sequence[ClusterCase] | None = None) -> list[str]:
    """Distinct scenario names, in first-seen file order."""
    seen: list[str] = []
    for case in clusters if clusters is not None else load_clusters():
        if case.scenario not in seen:
            seen.append(case.scenario)
    return seen


__all__ = [
    "COLUMNS",
    "ClusterCase",
    "DEFAULT_CASES_PATH",
    "cases_path",
    "format_result",
    "load_clusters",
    "run_all",
    "run_cluster",
    "scenarios",
]
