"""The seven rule scenarios of the order, one parametrised case per cluster.

Each row states the expectation for one import batch: how many groups, the tier
of the only group, and the exact warning codes in output order.
"""

from __future__ import annotations

import pytest

from contact_dedup.cases import load_clusters, run_cluster
from contact_dedup.models import TIER_SAME_PERSON, TIER_SUSPECTED

CLUSTERS = {case.cluster_id: case for case in load_clusters()}

SCENARIO_CASES = [
    # cluster, scenario, groups, tier, issue codes
    ("C01", "shared_phone", 0, None, ["SHARED_PHONE"] * 4),
    (
        "C02",
        "shared_phone",
        1,
        TIER_SAME_PERSON,
        ["CONTACT_COMPANY_CHANGED", "CONTACT_NAME_CONFLICT"],
    ),
    ("C03", "same_name_same_company", 0, None, ["NAME_IS_TITLE"]),
    ("C04", "same_name_same_company", 0, None, ["NAME_IS_TITLE", "NAME_IS_TITLE"]),
    (
        "C05",
        "same_mobile_diff_name",
        1,
        TIER_SAME_PERSON,
        ["CONTACT_NAME_CONFLICT", "NAME_IS_TITLE"],
    ),
    ("C06", "same_name_diff_company", 0, None, []),
    ("C07", "same_mobile_same_company", 1, TIER_SAME_PERSON, []),
    ("C08", "same_mobile_diff_company", 1, TIER_SAME_PERSON, ["CONTACT_COMPANY_CHANGED"]),
    (
        "C09",
        "same_mobile_diff_name",
        1,
        TIER_SAME_PERSON,
        ["CONTACT_COMPANY_CHANGED", "CONTACT_NAME_CONFLICT"],
    ),
    (
        "C10",
        "same_email",
        1,
        TIER_SAME_PERSON,
        ["CONTACT_COMPANY_CHANGED", "CONTACT_NAME_CONFLICT"],
    ),
    ("C11", "same_email", 1, TIER_SAME_PERSON, []),
    ("C12", "same_name_same_company", 1, TIER_SUSPECTED, []),
    ("C13", "same_mobile_same_company", 1, TIER_SAME_PERSON, []),
    ("C14", "same_name_same_company", 1, TIER_SUSPECTED, []),
    ("C15", "same_name_same_company", 1, TIER_SUSPECTED, []),
]


@pytest.mark.parametrize(("cluster_id", "scenario", "groups", "tier", "codes"), SCENARIO_CASES)
def test_scenario(cluster_id, scenario, groups, tier, codes):
    case = CLUSTERS[cluster_id]
    assert case.scenario == scenario
    result = run_cluster(case)
    assert result.summary["groups_total"] == groups
    assert [issue.code for issue in result.issues] == codes
    if groups:
        assert len(result.groups) == 1
        group = result.groups[0]
        assert group.tier == tier
        assert group.requires_manual is (tier == TIER_SUSPECTED)
        assert group.suggested_master in group.members
    else:
        assert result.groups == []


def test_seven_scenarios_are_all_covered():
    """The order asks for a data set covering seven rule scenarios."""
    names = []
    for case in load_clusters():
        if case.scenario not in names:
            names.append(case.scenario)
    assert len(names) == 7
    assert sorted(names) == sorted({row[1] for row in SCENARIO_CASES})


@pytest.mark.parametrize("scenario", [row[1] for row in SCENARIO_CASES])
def test_every_scenario_has_a_passing_cluster(scenario):
    """Every scenario is exercised by at least one batch that runs green."""
    batches = [row for row in SCENARIO_CASES if row[1] == scenario]
    assert batches
    for cluster_id, _, groups, _, _ in batches:
        result = run_cluster(CLUSTERS[cluster_id])
        assert result.summary["groups_total"] == groups
