"""Normalisation helpers for contact names, mobile numbers and e-mail addresses.

All three keys are derived from the raw cleaned values; the raw value is kept on
the Contact object so issue details can quote what the source actually said.
"""

from __future__ import annotations

import re
import unicodedata

# Zero-width and bidi marks that survive copy/paste from chat tools and PDFs.
_INVISIBLE_CHARS = "\u200b\u200c\u200d\u2060\ufeff\u00ad\u180e"
_INVISIBLE_TABLE = dict.fromkeys(map(ord, _INVISIBLE_CHARS), None)

_WHITESPACE = re.compile(r"\s+")
_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_LATIN = re.compile(r"[A-Za-z]")
_MOBILE_NOISE = re.compile(r"[\s\-().\u3000]")

# Longest first so a name such as 张总工 resolves to 总工 and not 工.
TITLE_SUFFIXES = (
    "总经理",
    "总工",
    "总监",
    "经理",
    "女士",
    "先生",
    "老师",
    "主任",
    "助理",
    "总",
    "工",
)

COMPOUND_SURNAMES = (
    "欧阳", "司马", "上官", "诸葛", "东方", "皇甫", "尉迟",
    "公孙", "慕容", "令狐", "长孙", "宇文", "司徒", "夏侯",
)

SINGLE_SURNAMES = (
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
    "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐费"
    "廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和"
    "穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜"
    "阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞"
    "万支柯管卢莫经房裘解应宗丁宣邓郁单杭洪包诸左石崔吉龚程邢裴陆荣翁"
    "荀羊惠甄曲封储靳段富乌焦巴牧山谷车侯全班仰秋仲伊宫宁仇栾暴甘厉戎"
    "祖武符刘景詹束龙叶幸司韶黎薄印宿白怀蒲鄂索咸赖卓蔺屠蒙池乔阴胥能"
    "苍双闻莘党翟谭贡劳姬申扶堵冉宰郦雍桑桂濮牛寿通边扈燕冀浦尚农温别"
    "庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终居衡步都耿满弘匡国文"
    "寇广禄阙东欧沃利蔚越夔隆师巩聂晁勾敖融冷訾辛阚简饶曾毋沙乜养鞠须"
    "丰巢关蒯相查后荆红游竺权逯盖益桓公"
)


def _strip_invisible(value: str) -> str:
    return value.translate(_INVISIBLE_TABLE)


def normalize_name(raw: str | None) -> str:
    """Return the comparison key for a contact name.

    Invisible characters are dropped, runs of whitespace collapse to one space,
    and the result is caseless. Latin names keep single spaces between tokens;
    names containing CJK characters lose the spaces entirely, because 张 三 and
    张三 are the same person in a Chinese member list.
    """
    if not raw:
        return ""
    value = unicodedata.normalize("NFKC", _strip_invisible(str(raw)))
    value = _WHITESPACE.sub(" ", value.replace("\u3000", " ")).strip()
    if not value:
        return ""
    if _CJK.search(value):
        return value.replace(" ", "")
    if _LATIN.search(value):
        return " ".join(value.split()).casefold()
    return value.casefold()


def title_suffix(raw: str | None) -> str:
    """Return the job-title suffix when the name is a form of address, else "".

    A name is a form of address when it is one or two surname characters plus a
    known title suffix, for example 张总, 李经理, 王女士, 欧阳总 or 张总工.
    """
    key = normalize_name(raw)
    if not key or len(key) > 4:
        return ""
    for suffix in TITLE_SUFFIXES:
        if not key.endswith(suffix) or len(key) <= len(suffix):
            continue
        surname = key[: -len(suffix)]
        if surname in COMPOUND_SURNAMES or (len(surname) == 1 and surname in SINGLE_SURNAMES):
            return suffix
    return ""


def is_title_name(raw: str | None) -> bool:
    """True when the value is a form of address such as 张总 or 王女士."""
    return bool(title_suffix(raw))


def normalize_mobile(raw: str | None) -> str:
    """Return an 11-digit mainland mobile number, or "" when unusable.

    Full-width digits and punctuation are folded, separators, spaces and
    brackets are removed, and a leading +86 / 0086 / 86 country code is dropped.
    Values that are not a mainland mobile number are treated as absent rather
    than guessed at.
    """
    if not raw:
        return ""
    value = unicodedata.normalize("NFKC", _strip_invisible(str(raw)))
    value = _MOBILE_NOISE.sub("", value)
    if value.startswith("+"):
        value = value[1:]
    if value.startswith("0086"):
        value = value[4:]
    elif value.startswith("86") and len(value) == 13:
        value = value[2:]
    if not value.isdigit():
        return ""
    if len(value) == 11 and value[0] == "1" and value[1] in "3456789":
        return value
    return ""


def normalize_email(raw: str | None) -> str:
    """Return the case-folded e-mail address, or "" when it is not addressable."""
    if not raw:
        return ""
    value = unicodedata.normalize("NFKC", _strip_invisible(str(raw))).strip().casefold()
    if value.count("@") != 1:
        return ""
    local, _, domain = value.partition("@")
    if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
        return ""
    return value


def normalize_company(raw: str | None) -> str:
    """Return the company match_key with whitespace and invisible marks removed.

    The match_key is produced by the company de-duplication step and is already
    canonical, so the value is only cleaned here, never re-cased.
    """
    if not raw:
        return ""
    return _WHITESPACE.sub("", unicodedata.normalize("NFKC", _strip_invisible(str(raw))))
