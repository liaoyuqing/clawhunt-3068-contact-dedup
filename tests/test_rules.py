"""Unit tests for the normalisation rules, grouping helpers and sinks."""

from __future__ import annotations

import json

import pytest

from contact_dedup import (
    CODE_CONTACT_COMPANY_CHANGED,
    CODE_CONTACT_NAME_CONFLICT,
    CODE_NAME_IS_TITLE,
    CODE_SHARED_PHONE,
    TIER_SAME_PERSON,
    TIER_SUSPECTED,
    find_contact_duplicates,
)
from contact_dedup.cases import DEFAULT_CASES_PATH, load_clusters, run_cluster
from contact_dedup.crm_stub import CrmContactStub
from contact_dedup.groups import SCORE_EMAIL, SCORE_MOBILE, SCORE_NAME_COMPANY
from contact_dedup.issue_sink import JsonLinesSink, MemorySink, rows_for
from contact_dedup.models import Contact
from contact_dedup.names import (
    is_title_name,
    normalize_company,
    normalize_email,
    normalize_mobile,
    normalize_name,
    title_suffix,
)

CLUSTERS = {case.cluster_id: case for case in load_clusters()}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("13800138000", "13800138000"),
        ("138 0013 8000", "13800138000"),
        ("+86 139-0000-6002", "13900006002"),
        ("＋86 139-0000-6002", "13900006002"),
        ("0086 139 0000 6002", "13900006002"),
        ("(139) 0000-6002", "13900006002"),
        ("1390000600", ""),
        ("12345678901", ""),
        ("座机 010-88886666", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_normalize_mobile(raw, expected):
    assert normalize_mobile(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("张三", "张三"),
        ("张 三", "张三"),
        ("张　三", "张三"),
        ("张\u200b三", "张三"),
        ("Alan Chen", "alan chen"),
        ("alan  chen", "alan chen"),
        ("", ""),
    ],
)
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HeJing.MK1019@Example.COM", "hejing.mk1019@example.com"),
        ("  hejing.mk1019@example.com  ", "hejing.mk1019@example.com"),
        ("not-an-email", ""),
        ("a@b", ""),
        ("a@@b.com", ""),
        ("", ""),
    ],
)
def test_normalize_email(raw, expected):
    assert normalize_email(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("张总", True),
        ("李经理", True),
        ("王女士", True),
        ("张总工", True),
        ("张三", False),
        ("总经理", False),
        ("公司", False),
        ("Alan Chen", False),
    ],
)
def test_is_title_name(raw, expected):
    assert is_title_name(raw) is expected


def test_company_key_keeps_case():
    assert normalize_company(" MK-1020 ") == "MK-1020"


def test_shared_phone_matching_is_exclusive():
    shared = Contact(record_id="S-1", name="甲", mobile="13800000000", company_match_key="MK-1")
    second = Contact(record_id="S-2", name="乙", mobile="13800000000", company_match_key="MK-2")
    third = Contact(record_id="S-3", name="丙", mobile="13800000000", company_match_key="MK-3")
    result = find_contact_duplicates([shared, second, third])
    assert result.groups == []
    assert result.summary["shared_numbers"][0]["distinct_names"] == 3


def test_two_names_share_number_without_switchboard():
    left = Contact(record_id="T-1", name="甲", mobile="13800000001", company_match_key="MK-1")
    right = Contact(record_id="T-2", name="乙", mobile="13800000001", company_match_key="MK-2")
    result = find_contact_duplicates([left, right])
    assert len(result.groups) == 1
    assert CODE_CONTACT_NAME_CONFLICT in result.issue_codes()
    assert CODE_CONTACT_COMPANY_CHANGED in result.issue_codes()


def test_email_match_scores_below_mobile():
    result = run_cluster(CLUSTERS["C11"])
    assert result.groups[0].score == SCORE_EMAIL
    assert result.groups[0].reason == "email:hejing.mk1019@example.com"


def test_group_score_is_weakest_link():
    """A mobile chain that also shares an e-mail is scored on the e-mail edge."""
    result = run_cluster(CLUSTERS["C10"])
    group = result.groups[0]
    assert group.reason == "mobile:13900006001"
    assert group.score == SCORE_EMAIL
    assert group.score < SCORE_MOBILE
    assert len(group.members) == 3


def test_name_company_group_is_suspected():
    result = run_cluster(CLUSTERS["C12"])
    group = result.groups[0]
    assert group.tier == TIER_SUSPECTED
    assert group.score == SCORE_NAME_COMPANY
    assert group.requires_manual is True
    assert group.reason == "name_company:马涛@MK-1020"


def test_master_prefers_real_name_over_title():
    result = run_cluster(CLUSTERS["C05"])
    assert result.groups[0].suggested_master == "CONTACT-0012"


def test_master_prefers_latest_record_on_tie():
    result = run_cluster(CLUSTERS["C13"])
    assert result.groups[0].suggested_master == "CONTACT-0030"


def test_issue_codes_cover_the_rule_document():
    codes = set()
    for cluster_id in ("C01", "C03", "C05", "C08"):
        codes.update(run_cluster(CLUSTERS[cluster_id]).issue_codes())
    assert codes == {
        CODE_SHARED_PHONE,
        CODE_NAME_IS_TITLE,
        CODE_CONTACT_NAME_CONFLICT,
        CODE_CONTACT_COMPANY_CHANGED,
    }


def test_provider_existing_records_are_used():
    result = run_cluster(CLUSTERS["C08"])
    assert result.summary["records_existing"] == 1
    assert result.summary["records_new"] == 1
    assert "CONTACT-0018" in result.groups[0].members


def test_provider_is_optional():
    left = Contact(record_id="U-1", name="苏小满", email="suman@example.com")
    right = Contact(record_id="U-2", name="苏小满", email="suman@example.com")
    result = find_contact_duplicates([left, right])
    assert len(result.groups) == 1
    assert result.summary["records_existing"] == 0


def test_duplicate_record_id_is_rejected():
    one = Contact(record_id="D-1", name="甲")
    two = Contact(record_id="D-1", name="乙")
    with pytest.raises(ValueError):
        find_contact_duplicates([one, two])


def test_crm_stub_reads_existing_rows_of_one_cluster():
    stub = CrmContactStub.from_cases_csv(DEFAULT_CASES_PATH, "C05")
    contacts = stub.list_contacts()
    assert [contact.record_id for contact in contacts] == ["CONTACT-0011"]
    assert stub.query_contacts(site_id="site-1", org_id="org-1") == contacts


def test_import_issue_rows_carry_the_required_fields():
    result = run_cluster(CLUSTERS["C08"])
    rows = rows_for(result)
    group_rows = [row for row in rows if row["row_type"] == "group"]
    issue_rows = [row for row in rows if row["row_type"] == "issue"]
    assert len(group_rows) == 1
    assert set(group_rows[0]) >= {
        "group_id",
        "tier",
        "score",
        "reason",
        "member_ids",
        "suggested_master",
    }
    assert group_rows[0]["member_ids"] == ["CONTACT-0018", "CONTACT-0019"]
    assert [row["code"] for row in issue_rows] == [CODE_CONTACT_COMPANY_CHANGED]


def test_json_lines_sink_round_trip(tmp_path):
    result = run_cluster(CLUSTERS["C09"])
    path = tmp_path / "import_issue.jsonl"
    written = JsonLinesSink(path).write(result)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert written == len(lines) == 3
    payloads = [json.loads(line) for line in lines]
    assert payloads[0]["row_type"] == "group"
    assert payloads[1]["code"] == CODE_CONTACT_COMPANY_CHANGED


def test_memory_sink_collects_rows():
    sink = MemorySink()
    assert sink.write(run_cluster(CLUSTERS["C12"])) == 1
    assert sink.rows[0]["tier"] == TIER_SUSPECTED
