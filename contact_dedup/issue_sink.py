"""import_issue writer.

Groups and warnings are written as JSON lines so the cleaning job can bulk
insert them into the import_issue table. The Sink protocol keeps the writer
replaceable: tests capture rows in memory, production may hold a database
session.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, Sequence

from .models import DedupResult


def rows_for(result: DedupResult) -> list[dict[str, Any]]:
    """Return the import_issue rows for one de-duplication result."""
    rows: list[dict[str, Any]] = [group.as_row() for group in result.groups]
    rows.extend(issue.as_row() for issue in result.issues)
    return rows


class IssueSink(Protocol):
    """Anything that can persist import_issue rows."""

    def write(self, result: DedupResult) -> int:
        """Persist the rows of one result and return the row count."""


@dataclass
class JsonLinesSink:
    """Write import_issue rows to a JSON-lines file, one row per line."""

    path: Path

    def write(self, result: DedupResult) -> int:
        rows = rows_for(result)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True))
                handle.write("\n")
        return len(rows)


@dataclass
class MemorySink:
    """Collect rows in memory; used by the tests."""

    rows: list[dict[str, Any]] = None

    def __post_init__(self) -> None:
        if self.rows is None:
            self.rows = []

    def write(self, result: DedupResult) -> int:
        written = rows_for(result)
        self.rows.extend(written)
        return len(written)


__all__ = ["IssueSink", "JsonLinesSink", "MemorySink", "rows_for"]
