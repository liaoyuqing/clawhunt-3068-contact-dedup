"""Command line entry point: run the case file and print canonical lines.

    python -m contact_dedup.cli --out docs/checks/actual_answers.txt

Each line is either CLUSTER (one import batch), GROUP (a duplicate group) or
ISSUE (an import_issue warning), which makes the output diffable against
tests/cases/expected_answers.txt.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .cases import cases_path, format_result, load_clusters, run_cluster
from .issue_sink import rows_for


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the fabricated contact de-duplication cases.")
    parser.add_argument("--cases", default=None, help="case file to read (defaults to tests/cases/contact_cases.csv)")
    parser.add_argument("--out", default=None, help="write the canonical lines to this file as well")
    parser.add_argument("--issues-out", default=None, help="write import_issue rows as JSON lines to this file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = cases_path(args.cases)
    lines: list[str] = []
    rows: list[dict] = []
    for case in load_clusters(source):
        result = run_cluster(case)
        lines.extend(format_result(case, result))
        rows.extend(rows_for(result))
    text = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    if args.issues_out:
        Path(args.issues_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.issues_out).write_text(
            "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
            encoding="utf-8",
            newline="\n",
        )
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
