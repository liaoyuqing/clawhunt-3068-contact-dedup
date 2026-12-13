"""Diff the canonical run output against the expected answers.

Comparison and the printed fingerprint both work on normalised lines, so the
result is the same whether the files were checked out with CRLF or LF endings.
Exit code 0 means identical, 1 means the unified diff is printed below.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
from pathlib import Path


def read_lines(path: Path) -> list[str]:
    return [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def digest(lines: list[str]) -> str:
    """Fingerprint of the normalised content, independent of line endings."""
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Diff the canonical run output against the expected answers.")
    parser.add_argument("--expected", default="tests/cases/expected_answers.txt")
    parser.add_argument("--actual", default="docs/checks/actual_answers.txt")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    expected_path = Path(args.expected)
    actual_path = Path(args.actual)
    expected = read_lines(expected_path)
    actual = read_lines(actual_path)
    diff = list(
        difflib.unified_diff(expected, actual, fromfile="expected", tofile="actual", lineterm="")
    )
    changed = [line for line in diff if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    print(f"expected_file={expected_path.as_posix()}")
    print(f"actual_file={actual_path.as_posix()}")
    print(f"expected_lines={len(expected)}")
    print(f"actual_lines={len(actual)}")
    print(f"expected_sha256={digest(expected)}")
    print(f"actual_sha256={digest(actual)}")
    print(f"diff_lines={len(diff)}")
    print(f"changed_lines={len(changed)}")
    if diff:
        print("\n".join(diff))
        print("RESULT=DIFF")
        return 1
    print("RESULT=MATCH")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
