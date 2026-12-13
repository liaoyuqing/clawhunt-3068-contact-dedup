# contact-dedup

联系人查重（去重）模块：把一次清洗后的联系人名单与系统内已有联系人一起比对，
按手机号、邮箱、以及「姓名 + 企业」三条通道判定重复，输出可直接写入 `import_issue`
表的分组与问题记录。

对应订单 **S2-IMP-015 会员空间平台 · 联系人查重**。
提案中写作 `dedup/models.py`、`dedup/names.py`、`dedup/rules.py`、`dedup/groups.py`、
`dedup/issue_sink.py` 的五个模块，在本仓库即 `contact_dedup/models.py`、
`contact_dedup/names.py`、`contact_dedup/rules.py`、`contact_dedup/groups.py`、
`contact_dedup/issue_sink.py`（包名 `contact_dedup`，模块职责一一对应，未增删模块）。

---

## 1. 依赖与运行环境

| 项目 | 版本 / 说明 |
| --- | --- |
| Python | 3.11 及以上（实测 3.11.9） |
| 运行时依赖 | 无。仅用标准库 `csv` / `re` / `unicodedata` / `dataclasses` / `hashlib` / `difflib` |
| 测试依赖 | `pytest >= 8`（实测 pytest 8.3.4） |
| 数据库 | 本模块不连库。`CrmContactStub` 以内存列表或 CSV 冒充 CRM 联系人查询接口；接入时实现 `ContactProvider` 协议即可 |
| 平台 | 任意平台；仓库内 `tools/run_checks.ps1` 是 Windows PowerShell 版一键取证脚本，其它平台按第 4 节逐条执行即可 |

安装（只装测试依赖，包本身零依赖）：

```bash
python -m pip install "pytest>=8"
```

可选：以可编辑模式安装，获得 `contact-dedup` 命令行入口。

```bash
python -m pip install -e .
```

## 2. 目录结构

```
contact_dedup/
  __init__.py      公开入口 find_contact_duplicates 与全部常量
  models.py        Contact / Issue / DupGroup / DedupResult 数据模型
  names.py         姓名、手机号、邮箱、企业键的规范化
  rules.py         查重主流程（称谓 → 共用号码 → 强键聚类 → 姓名+企业）
  groups.py        并查集聚类、tier/score/主记录选取
  issue_sink.py    import_issue 行映射与 JSONL / 内存写入器
  crm_stub.py      CRM 联系人查询接口桩
  cases.py         虚构用例读取与批次运行
  cli.py           命令行入口
tests/
  cases/contact_cases.csv        34 条虚构联系人 / 15 个导入批次 / 7 类场景
  cases/expected_answers.txt     预期答案（42 行）
  test_acceptance.py             4 条 AC 具名断言 + 边界
  test_scenarios.py              7 场景参数化
  test_rules.py                  规范化与聚类单元测试
tools/
  compare_answers.py   预期答案逐行比对，输出 diff_lines 与 RESULT
  ac_evidence.py       生成 evidence/ac1..ac4.txt
  run_checks.ps1       一键跑全部检查并落 docs/checks/*.log
evidence/          ac1..ac4 取证输出
docs/checks/       实跑日志与实跑答案
```

## 3. 清洗与查重规则

### 3.1 规范化（`contact_dedup/names.py`）

| 字段 | 处理 | 示例 |
| --- | --- | --- |
| 姓名 | NFKC 折叠全角/兼容字符；删除零宽与双向控制符（U+200B/200C/200D/2060/FEFF/00AD/180E）；空白折叠；含 CJK 时删除全部空格；拉丁字母统一 `casefold` 并保留单词间单空格 | `张　三`、`张 三` → `张三`；`Alan Chen`、`alan  chen` → `alan chen` |
| 称谓姓名 | 姓（1 个单姓或 2 字复姓）+ 职务后缀，最长后缀优先；长度 > 4 不判定 | `张总`→后缀 `总`；`张总工`→`总工`（不是 `工`）；`欧阳总`→`总` |
| 手机号 | NFKC；删除空格、连字符、圆点、圆括号、全角空格；去 `+`；去 `0086` / 长度 13 的 `86` 前缀；必须是 11 位且 `1[3-9]` 开头，否则视为「无手机号」 | `＋86 139-0000-6002` → `13900006002`；`010-88886666` → `""` |
| 邮箱 | NFKC + 去首尾空白 + `casefold`；必须恰好 1 个 `@`，本地部分非空，域名含 `.` 且不以 `.` 开头结尾 | `HeJing.MK1019@Example.COM` → `hejing.mk1019@example.com` |
| 企业 | 只清空白与不可见字符，**不改大小写**——企业 `match_key` 已由企业查重步骤规范化 | ` MK-1020 ` → `MK-1020` |

职务后缀表：`总经理`、`总工`、`总监`、`经理`、`女士`、`先生`、`老师`、`主任`、`助理`、`总`、`工`（顺序即最长优先）。

### 3.2 判定顺序（`contact_dedup/rules.py`）

1. **称谓先行**：任何称谓姓名先记 `NAME_IS_TITLE`，此后不进入姓名通道。
2. **共用号码统计**：按规范化手机号聚集姓名键；同一号码出现 **≥3 个不同姓名** 即判定为总机/共用号，对该号码下每一条记录记 `SHARED_PHONE`，并把该号码 **整体移出自动匹配**（不再产生任何手机边）。
3. **强键聚类**：手机号相同、邮箱相同各自成一个连通分量，并查集取并集，因此「甲同号乙、乙同邮箱丙」会传递成簇。
4. **姓名 + 企业**：仅对 **既无手机号也无邮箱** 且非称谓的记录，用（姓名键，企业键）配对，得到 `tier=suspected` 的疑似重复，必须人工裁决。
5. **组内复核**：同号但企业不唯一 → 对每个与企业不一致的非主记录记 `CONTACT_COMPANY_CHANGED`（保留任职历史，不覆盖旧记录）；同号但姓名不唯一 → 记 `CONTACT_NAME_CONFLICT`。
6. 同名但企业与号码都不同 → 三条通道均不命中，**不进入任何重复组**。

### 3.3 置信度与主记录

| 通道 | kind | score | tier |
| --- | --- | --- | --- |
| 手机号相同 | `mobile` | `1.00` | `same_person` |
| 邮箱相同 | `email` | `0.95` | `same_person` |
| 姓名 + 企业相同（无号码无邮箱） | `name_company` | `0.60` | `suspected`（`requires_manual=true`） |

- 组分数取 **路径最弱一环**（`min`），不取平均：同时存在手机边与邮箱边的簇记 `0.95`。
- `suggested_master` 依次比较：字段完整度 → 真实姓名优先于称谓 → 有手机号优先 → `updated_at` 更新 → `record_id` 较大（保证跨次运行稳定）。
- `reason` 取最强通道的代表键，形如 `mobile:13900004001`、`email:hejing.mk1019@example.com`、`name_company:马涛@MK-1020`。

### 3.4 问题代码表（写入 `import_issue`）

| 代码 | 触发条件 | detail 示例 |
| --- | --- | --- |
| `NAME_IS_TITLE` | 姓名是称谓形式（`张总`、`李经理`、`王女士`…），不参与姓名匹配 | `name=张总 suffix=总` |
| `SHARED_PHONE` | 同一手机号关联 ≥3 个不同姓名，该号退出自动匹配 | `mobile=13800138000 names=3` |
| `CONTACT_NAME_CONFLICT` | 同号成组但姓名不一致 | `name=赵磊 master=钱进` |
| `CONTACT_COMPANY_CHANGED` | 同号成组但企业不一致（同一人换企业，保留任职历史） | `mobile=13900004001 company=MK-1013 -> MK-1014` |

### 3.5 输出字段

`find_contact_duplicates(new_records, existing_provider=None) -> DedupResult`，`DedupResult` 可直接解包为 `(groups, issues, summary)`。

- `groups[i]`：`group_id`（`G001`…）、`tier`、`score`、`reason`、`members`（含系统内已有记录）、`suggested_master`、`kind`、`requires_manual`。
- `issues[i]`：`code`、`record_id`、`detail`，按 `(record_id, code, detail)` 排序。
- `summary`：`records_total/new/existing`、`groups_total/same_person/suspected`、`issues_total`、`issues_by_code`、`shared_numbers`（含 `mobile`/`distinct_names`/`record_ids`）、`title_records`。

## 4. 运行与逐条 AC 复现

所有命令在仓库根目录执行。Windows 控制台如需正确显示中文，先设置环境变量 `PYTHONUTF8=1`。

### 4.1 跑全部检查（推荐）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/run_checks.ps1
```

它依次执行编译检查、CLI、pytest、逐行比对、取证生成，并把输出落到 `docs/checks/*.log`。
实测输出：

```
compile_exit=0
cli_exit=0
pytest_exit=0
acceptance_exit=0
scenarios_exit=0
compare_exit=0
evidence_exit=0
95 passed
expected_lines=42
actual_lines=42
expected_sha256=14ae32ac5f6835bb
actual_sha256=14ae32ac5f6835bb
diff_lines=0
changed_lines=0
RESULT=MATCH
```

### 4.2 AC1 —— 同一手机号关联 3 个不同姓名记 SHARED_PHONE 且不再自动匹配

```bash
python -m pytest -q tests/test_acceptance.py::test_ac1_shared_phone -s
```

预期：`1 passed`，屏幕打印 `shared=13800138000 names=3 groups=0`；`groups_total=0`、`SHARED_PHONE` 共 4 条。
取证：`evidence/ac1.txt` 首行即该打印，其后是 C01 批次的规范行。

### 4.3 AC2 —— 「张总」形式返回 NAME_IS_TITLE 且不参与姓名匹配

```bash
python -m pytest -q tests/test_acceptance.py -k "ac2" -s
```

预期：`5 passed`。C03 批次（`张总` 与 `张三` 同企业、均无号码）产出 `NAME_IS_TITLE|CONTACT-0007|name=张总 suffix=总` 且 `groups=0`；C05 批次证明称谓记录即使被排除姓名通道，仍能靠手机号成组（`same_mobile_group_kept=1`）。
取证：`evidence/ac2.txt`。

### 4.4 AC3 —— 同名但企业与号码都不同，不进入任何重复组

```bash
python -m pytest -q tests/test_acceptance.py::test_ac3_same_name_not_grouped -s
```

预期：`1 passed`。C06 两条 `王伟` 企业 `MK-1010`/`MK-1011`、号码 `13900002001`/`13900002002`，`groups=0`、`issues=0`。
取证：`evidence/ac3.txt`。

### 4.5 AC4 —— 同号不同企业返回 CONTACT_COMPANY_CHANGED，7 场景全通过

```bash
python -m pytest -q tests/test_acceptance.py::test_ac4_company_changed -s
python -m pytest -q tests/test_acceptance.py::test_ac4_seven_scenarios_exist
python -m pytest -q tests/test_scenarios.py
```

预期：前两条各 `1 passed`，最后一条 `31 passed`。C08 批次 `same_person|1.00|mobile:13900004001|CONTACT-0018,CONTACT-0019`，主记录 `CONTACT-0019`，问题 `CONTACT_COMPANY_CHANGED|CONTACT-0018|mobile=13900004001 company=MK-1013 -> MK-1014`，两条记录都在组内（任职历史保留，未被覆盖）。
7 场景：`shared_phone`、`same_name_same_company`、`same_mobile_diff_name`、`same_name_diff_company`、`same_mobile_same_company`、`same_mobile_diff_company`、`same_email`。
取证：`evidence/ac4.txt`。

### 4.6 全量测试

```bash
python -m pytest -q -p no:randomly
```

预期 `95 passed`：`tests/test_acceptance.py` 16 条、`tests/test_scenarios.py` 31 条、`tests/test_rules.py` 48 条。
（`-p no:randomly` 只是关掉本机全局安装的 pytest-randomly 插件以满足确定性输出，仓库本身不依赖它。）

### 4.7 样例数据与预期答案逐行比对

```bash
python -m contact_dedup.cli --out docs/checks/actual_answers.txt
python tools/compare_answers.py
```

`tests/cases/contact_cases.csv` 共 34 条虚构记录、15 个导入批次；`tests/cases/expected_answers.txt` 是人工定稿的 42 行预期答案。
比对脚本按行 diff，实测 `diff_lines=0 changed_lines=0 RESULT=MATCH`、退出码 0；日志见 `docs/checks/compare.log`。
若两者不一致，脚本会打印 unified diff 并以退出码 1 结束。

## 5. 嵌入到会员空间后端

```python
from contact_dedup import find_contact_duplicates
from contact_dedup.models import Contact
from contact_dedup.issue_sink import JsonLinesSink

records = [Contact(record_id=row["id"], name=row["name"], mobile=row["mobile"],
                   email=row["email"], company_match_key=row["company_match_key"],
                   title=row["title"], updated_at=row["updated_at"]) for row in cleaned_rows]

result = find_contact_duplicates(records, existing_provider=crm_contact_query)
JsonLinesSink("import_issue.jsonl").write(result)
for issue in result.issues:
    ...  # 落 import_issue 表
```

`existing_provider` 只需实现 `list_contacts()`（见 `contact_dedup.rules.ContactProvider`）；
`crm_stub.CrmContactStub` 是同一协议的假实现，用于测试与本地演示。

## 6. 数据与合规

`tests/cases/contact_cases.csv` 中姓名、手机号（`138`/`139` 段虚构号）、邮箱（`example.com`）、
企业（`MK-` 前缀匹配键）均为构造数据，不含任何真实客户信息。
