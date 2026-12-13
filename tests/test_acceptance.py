"""Acceptance tests: one named test per acceptance criterion of the order.

The four criteria are quoted verbatim in the module docstring of each test so
the mapping between the order text and the assertion is explicit.
"""

from __future__ import annotations

import pytest

from contact_dedup import (
    CODE_CONTACT_COMPANY_CHANGED,
    CODE_CONTACT_NAME_CONFLICT,
    CODE_NAME_IS_TITLE,
    CODE_SHARED_PHONE,
    TIER_SAME_PERSON,
    find_contact_duplicates,
)
from contact_dedup.cases import load_clusters, run_cluster, scenarios
from contact_dedup.models import DUPLICATE_CODES, Contact
from contact_dedup.names import is_title_name, title_suffix

CLUSTERS = {case.cluster_id: case for case in load_clusters()}


def run(cluster_id: str):
    return run_cluster(CLUSTERS[cluster_id])


def test_ac1_shared_phone():
    """AC1: 同一手机号关联 3 个不同姓名时记 SHARED_PHONE 且不再自动匹配."""
    result = run("C01")
    shared = result.summary["shared_numbers"]
    assert len(shared) == 1
    assert shared[0]["mobile"] == "13800138000"
    assert shared[0]["distinct_names"] == 3
    assert shared[0]["record_ids"] == [
        "CONTACT-0001",
        "CONTACT-0002",
        "CONTACT-0003",
        "CONTACT-0004",
    ]
    assert [issue.code for issue in result.issues].count(CODE_SHARED_PHONE) == 4
    # The number is out of automatic matching, so no group may be formed at all.
    assert result.groups == []
    assert result.summary["groups_total"] == 0
    print(
        f"shared={shared[0]['mobile']} names={shared[0]['distinct_names']} groups={len(result.groups)}"
    )


def test_ac1_two_names_still_use_the_number():
    """AC1 boundary: the switchboard threshold is three names, not two."""
    result = run("C02")
    assert result.summary["shared_numbers"] == []
    assert len(result.groups) == 1
    assert result.groups[0].members == ("CONTACT-0005", "CONTACT-0006")
    assert result.groups[0].reason == "mobile:13800138002"


@pytest.mark.parametrize(
    ("name", "suffix"),
    [
        ("张总", "总"),
        ("李经理", "经理"),
        ("王女士", "女士"),
        ("张总工", "总工"),
        ("赵工", "工"),
        ("陈老师", "老师"),
        ("欧阳总", "总"),
    ],
)
def test_ac2_title_forms(name, suffix):
    """AC2 part one: every documented form of address is recognised."""
    assert is_title_name(name) is True
    assert title_suffix(name) == suffix


def test_ac2_title_name():
    """AC2: 「张总」形式的姓名返回 NAME_IS_TITLE 且不参与姓名匹配."""
    result = run("C03")
    title_issues = [issue for issue in result.issues if issue.code == CODE_NAME_IS_TITLE]
    assert [issue.record_id for issue in title_issues] == ["CONTACT-0007"]
    assert title_issues[0].detail == "name=张总 suffix=总"
    # CONTACT-0007 张总 and CONTACT-0008 张三 share company MK-1007 but no key,
    # so the title record must not be paired with the real name.
    assert result.groups == []
    assert result.summary["groups_total"] == 0


def test_ac2_identical_title_names_never_pair():
    """AC2 boundary: even two identical titles in one company are not paired."""
    result = run("C04")
    assert [issue.code for issue in result.issues] == [CODE_NAME_IS_TITLE, CODE_NAME_IS_TITLE]
    assert result.groups == []


def test_ac2_title_record_still_matches_by_mobile():
    """AC2 boundary: dropping the name channel must not drop the record."""
    result = run("C05")
    assert len(result.groups) == 1
    group = result.groups[0]
    assert group.members == ("CONTACT-0011", "CONTACT-0012")
    assert group.reason == "mobile:13900001005"
    assert [issue.code for issue in result.issues] == [CODE_CONTACT_NAME_CONFLICT, CODE_NAME_IS_TITLE]
    # Same company, so no company-change warning.
    assert CODE_CONTACT_COMPANY_CHANGED not in [issue.code for issue in result.issues]


def test_ac3_same_name_not_grouped():
    """AC3: 同名但企业与号码都不同的两条记录不进入任何重复组."""
    result = run("C06")
    assert result.groups == []
    assert result.issues == []
    assert set(result.issue_codes()) & DUPLICATE_CODES == set()
    for record_id in ("CONTACT-0013", "CONTACT-0014"):
        assert result.groups_for(record_id) == []


def test_ac4_company_changed():
    """AC4: 手机号相同、企业不同时返回 CONTACT_COMPANY_CHANGED."""
    result = run("C08")
    assert len(result.groups) == 1
    group = result.groups[0]
    assert group.tier == TIER_SAME_PERSON
    # Employment history: both records survive, the old one is not overwritten.
    assert group.members == ("CONTACT-0018", "CONTACT-0019")
    assert group.suggested_master == "CONTACT-0019"
    changed = [issue for issue in result.issues if issue.code == CODE_CONTACT_COMPANY_CHANGED]
    assert len(changed) == 1
    assert changed[0].record_id == "CONTACT-0018"
    assert changed[0].detail == "mobile=13900004001 company=MK-1013 -> MK-1014"
    print(f"code={changed[0].code} master={group.suggested_master} members={len(group.members)}")


def test_ac4_seven_scenarios_exist():
    """AC4 part two: the data set carries all seven rule scenarios."""
    found = scenarios(load_clusters())
    assert found == [
        "shared_phone",
        "same_name_same_company",
        "same_mobile_diff_name",
        "same_name_diff_company",
        "same_mobile_same_company",
        "same_mobile_diff_company",
        "same_email",
    ]


def test_api_returns_unpackable_result():
    """The documented entry point works with a provider and unpacks as a tuple."""
    left = Contact(record_id="R-1", name="钱多多", mobile="13900009999", company_match_key="MK-9001")
    right = Contact(record_id="R-2", name="钱多多", mobile="13900009999", company_match_key="MK-9002")
    groups, issues, summary = find_contact_duplicates([left, right])
    assert len(groups) == 1
    assert summary["records_total"] == 2
    assert [issue.code for issue in issues] == [CODE_CONTACT_COMPANY_CHANGED]
