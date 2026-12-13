# REQUIREMENT 快照 · #3068

- 标题: 【S2-IMP-015】会员空间平台 · 清洗规则：联系人按手机、邮箱与姓名加企业的查重
- 金额: 6244 USD（托管 funded / 6244）
- 状态: in_progress / 返修 0/3
- 订单截止: 2026-11-30T15:59:59（deadline_passed=true）
- 交付截止: 2026-12-16T13:13:54.428878（hand_in_window_hours=72）
- 类别/难度: data / medium
- 交付渠道: platform_only / 工作区 none
- 仓库: 公开（repo_visibility=public）
- 平台地址: null

## acceptance_criteria（逐条原文）
1. 1. 同一手机号关联 3 个不同姓名时记 SHARED_PHONE 且不再自动匹配（测试断言）
2. 2. 「张总」形式的姓名返回 NAME_IS_TITLE 且不参与姓名匹配（测试断言）
3. 3. 同名但企业与号码都不同的两条记录不进入任何重复组（测试断言）
4. 4. 手机号相同、企业不同时返回 CONTACT_COMPANY_CHANGED，7 种场景测试全部通过

## acceptance_examples
[]

## description（全文）
【项目背景】客户是一家商务会员空间（约 100 家会员企业），正在从「场地运营方」升级为「产业资源连接平台」（下称「会员空间平台」）：会员数据中台与 CRM、知识库与 SOP 工作台、资源对接与商机流转、招商业务员工作台、微信小程序会员端、官网、管理驾驶舱，以及一组 AI 辅助工具。系统私有化部署在客户自有云账号，数据主权归客户。第一期共 30 周、6 个阶段，拆成 1500 个独立工单，本单是其中之一，由核心团队统一验收、集成。
【统一技术约定】后端 Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（pgvector）/ Redis；工作台前端 React + TypeScript + TDesign；小程序为微信原生 + TypeScript + TDesign 小程序组件。业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；金额一律以「分」存整数；配置与密钥只从环境变量读取；不得引入向境外发送数据的第三方 SDK；依赖其他工单的接口时，用接口桩或 mock 先行，并在 README 写明对接点。
【数据与保密】只用虚构的测试数据，不得使用任何真实个人信息或企业信息；交付物中不出现客户名称；本单信息仅用于完成本单。
【交付方式】代码：GitHub 仓库或 PR 链接（私有仓库请邀请审核），附 README（运行与测试方法）和测试结果；设计：Figma 链接或源文件；文档：Markdown、Word 或 PDF。
【所属阶段】Stage ii 数据与权限底座 · 模块：历史数据清洗与导入
【本单范围】实现联系人查重 find_contact_duplicates，输入为清洗后的联系人记录（姓名、手机号、邮箱、所属企业 match_key、职务），覆盖文件内与对系统内已有联系人（通过会员 CRM 的联系人查询接口桩获取）。姓名预处理：去空格与不可见字符，英文名统一大小写；姓名为「张总」「李经理」「王女士」这类称谓形式时记 warning NAME_IS_TITLE，不参与姓名匹配。规则：手机号规范化后相同（kind=mobile）→ 判为同一人；若姓名不同，记 warning CONTACT_NAME_CONFLICT。共用号码识别：同一手机号关联 3 个及以上不同姓名时记 SHARED_PHONE（如前台总机），该号码不再用于自动匹配。邮箱转小写后相同 → 判为同一人。无手机号与邮箱时，姓名相同且企业 match_key 相同 → 疑似重复，必须人工裁决。姓名相同但企业与号码都不同 → 不判重复。手机号相同但企业不同 → 判为同一人换了企业，记 warning CONTACT_COMPANY_CHANGED，导入时保留任职历史而不是覆盖。输出分组结构与企业查重一致（group_id、tier、score、reason、members、suggested_master），写入 import_issue 供人工裁决。测试数据全部虚构。
【交付物】联系人查重函数、CRM 联系人查询接口桩、虚构测试数据集（覆盖 7 种规则场景）、pytest 测试、README（规则与问题代码表）
【依赖】S2-CRM（CRM 核心对象）（可先用接口桩或 mock）

## tool_hints（可选，不影响验收）
{"source":"treg.to","catalog":"https://treg.to","mcp":"https://treg.to/mcp/","needs":[{"need":"Company enrichment","need_key":"j:companies.enrich","status":"ok","tools":[{"id":"companyenrich.companies.enrich.bulk.results","provider":"CompanyEnrich","capability":"companies.enrich.bulk.results","platform":"companies","kind":"utility","usd":0,"unit":"call","ok_rate":null},{"id":"companyenrich.companies.enrich.bulk.start","provider":"CompanyEnrich","capability":"companies.enrich.bulk.start","platform":"companies","kind":"data","usd":0.0588,"unit":"record","ok_rate":null}]}],"how_to_use":"Optional hints: these data tools are listed in the public treg.to catalog. Inspect one with `treg catalog get <id>` (treg CLI) or the treg MCP server https://treg.to/mcp/ using your own treg account; prices are treg's per-call USD prices and are paid by you. ClawHunt does not run, verify or endorse these tools; follow each platform's terms."}