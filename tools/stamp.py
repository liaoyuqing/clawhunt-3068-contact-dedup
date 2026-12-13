"""Stamp a log file with the environment header used by docs/checks/*.log."""

from __future__ import annotations

import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def git_head(root: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "n/a"
    return out.stdout.strip() or "n/a"


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: python tools/stamp.py <log path>")
        return 2
    target = Path(args[0])
    target.parent.mkdir(parents=True, exist_ok=True)
    head = Path(__file__).resolve().parent.parent
    try:
        import pytest

        pytest_version = pytest.__version__
    except ImportError:
        pytest_version = "n/a"
    lines = [
        f"# generated {datetime.now().isoformat(timespec='seconds')}",
        f"# python {platform.python_version()} {sys.version.split()[0]} platform={platform.platform()}",
        f"# pytest {pytest_version}",
        f"# git {git_head(head)}",
        "",
    ]
    previous = target.read_text(encoding="utf-8") if target.exists() else ""
    body = previous.split("\n\n", 1)[-1] if previous.startswith("# generated") else previous
    target.write_text("\n".join(lines) + ("\n" + body if body else ""), encoding="utf-8")
    print(f"stamped {target.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
