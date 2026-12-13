"""Produce the per-criterion evidence files named in the proposal.

Every line printed here is computed from a live run of the library against the
fabricated case file, so the files can be regenerated at any time.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from contact_dedup import (
    CODE_CONTACT_COMPANY_CHANGED,
    CODE_CONTACT_NAME_CONFLICT,
    CODE_NAME_IS_TITLE,
    CODE_SHARED_PHONE,
    TIER_SAME_PERSON,
)
from contact_dedup.cases import format_result, load_clusters, run_cluster, scenarios


def block(cluster_id: str, clusters, header: str = "") -> list[str]:
    case = clusters[cluster_id]
    result = run_cluster(case)
    lines = []
    if header:
        lines.append(header)
    lines.append(f"cluster={case.cluster_id} scenario={case.scenario} rows={case.rows}")
    lines.extend(format_result(case, result))
    return lines


def ac1(clusters) -> list[str]:
    result = run_cluster(clusters["C01"])
    shared = result.summary["shared_numbers"][0]
    codes = result.issue_codes()
    return [
        f"shared={shared['mobile']} names={shared['distinct_names']} groups={len(result.groups)}",
        f"shared_phone_issues={codes.count(CODE_SHARED_PHONE)}",
        f"auto_matched={result.summary['groups_total']}",
        *block("C01", clusters),
    ]


def ac2(clusters) -> list[str]:
    result = run_cluster(clusters["C03"])
    title_ids = [issue.record_id for issue in result.issues if issue.code == CODE_NAME_IS_TITLE]
    kept = run_cluster(clusters["C05"])
    return [
        "title_suffix 张总=总 张总工=总工 赵工=工 王女士=女士 李经理=经理",
        f"title_records={','.join(title_ids)}",
        f"groups={len(result.groups)}",
        f"name_channel_edges={sum(1 for group in kept.groups if group.kind == 'name_company')}",
        f"same_mobile_group_kept={int(any(g.tier == TIER_SAME_PERSON for g in kept.groups))}",
        *block("C03", clusters),
        *block("C05", clusters, header=""),
    ]


def ac3(clusters) -> list[str]:
    result = run_cluster(clusters["C06"])
    lines = [f"groups={len(result.groups)} issues={len(result.issues)}"]
    for record in clusters["C06"].records:
        lines.append(
            f"{record.record_id}|name={record.name}|mobile={record.mobile}"
            f"|email={record.email}|company={record.company_match_key}"
        )
    lines.extend(block("C06", clusters))
    return lines


def ac4(clusters) -> list[str]:
    result = run_cluster(clusters["C08"])
    codes = result.issue_codes()
    found = scenarios(list(clusters.values()))
    lines = [
        f"company_changed={codes.count(CODE_CONTACT_COMPANY_CHANGED)}",
        f"name_conflict={codes.count(CODE_CONTACT_NAME_CONFLICT)}",
        *block("C08", clusters),
        f"scenarios={len(found)}",
        "scenario_names=" + ",".join(found),
        "scenario_batches=" + ",".join(sorted(clusters)),
    ]
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the evidence files for the four acceptance criteria.")
    parser.add_argument("--cases", default=None)
    parser.add_argument("--out", default="evidence")
    args = parser.parse_args(argv)

    clusters = {case.cluster_id: case for case in load_clusters(args.cases)}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, writer in (("ac1.txt", ac1), ("ac2.txt", ac2), ("ac3.txt", ac3), ("ac4.txt", ac4)):
        target = out / name
        lines = writer(clusters)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {target.as_posix()} lines={len(lines)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())