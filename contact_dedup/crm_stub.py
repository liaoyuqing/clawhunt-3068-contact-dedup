"""CRM contact query interface stub.

The member CRM core objects belong to a separate work package. Until that
package ships, the cleaning pipeline reads stored contacts through this stub,
which exposes the same shape as the planned interface:

    list_contacts()  -> contacts already stored for the site being imported
    query_contacts() -> same data, scoped by site_id / org_id

Replacing the stub with a real adapter means implementing those two methods on
top of the CRM contact query endpoint; the rules themselves do not change.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from .models import Contact


@dataclass
class CrmContactStub:
    """In-memory stand-in for the CRM contact query endpoint."""

    contacts: tuple[Contact, ...] = ()
    site_label: str = "site-under-import"
    calls: list[str] = field(default_factory=list)

    def list_contacts(self) -> list[Contact]:
        self.calls.append("list_contacts")
        return list(self.contacts)

    def query_contacts(self, site_id: str | None = None, org_id: str | None = None) -> list[Contact]:
        """Return the stored contacts, scoped by site and org when supplied.

        The stub only has one site, so the filters are recorded and ignored;
        the real adapter maps them onto the CRM query parameters.
        """
        self.calls.append(f"query_contacts:{site_id or '*'}:{org_id or '*'}")
        return list(self.contacts)

    @classmethod
    def from_rows(cls, rows: Iterable[Contact]) -> "CrmContactStub":
        return cls(contacts=tuple(rows))

    @classmethod
    def from_cases_csv(cls, path: str | Path, cluster_id: str, origin: str = "existing") -> "CrmContactStub":
        """Build a stub from the rows of one cluster in the fabricated case file."""
        rows: list[Contact] = []
        with Path(path).open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["cluster_id"] != cluster_id or row["origin"] != origin:
                    continue
                rows.append(
                    Contact(
                        record_id=row["record_id"],
                        name=row["name"],
                        mobile=row["mobile"],
                        email=row["email"],
                        company_match_key=row["company_match_key"],
                        title=row["title"],
                        updated_at=row["updated_at"],
                        origin=row["origin"],
                    )
                )
        return cls(contacts=tuple(rows))


__all__ = ["CrmContactStub"]
