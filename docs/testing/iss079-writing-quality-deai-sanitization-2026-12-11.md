为什么有这个文件：记录 ISSUE-079 的只读溯源结论、验证方式、通过/失败项与未覆盖范围。

它解决什么问题：把真机验收快照证据、四项溯源结论与全套门禁实跑结果集中存档，供 QA/PD/PM 复核对照。

# ISSUE-079 验证记录（2026-12-11）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-079](../../issues/ISSUE-079.md) |
| 任务 | [BE-ISS079-T01](../tasks/ISS079-WRITING-QUALITY-DEAI-SANITIZATION.md#be-iss079-t01) |
| 基线 | origin/main @ 327728a（PR #71 合入后） |
| 证据输入 | 本机 `C:	mp\icg-validation-327728a\`（生成后快照、解析后快照、导出 docx、扫查报告；只读，不入库） |

## 一、开工前只读溯源四项结论（基于 327728a 快照，零盲猜）

### 1. 外单位实体与历史日期穿透路径

- 6.2 节正文「……成熟实践包括〈外单位保险公司分公司全称〉、〈外部科技公司全称〉等项目中建立的……」与 5.1 节「……在2023年8月29日的故障处置中验证有效性……」均可在生成后快照正文与导出 docx 中复现。
- 快照 `technical_rag_audit` 显示：故障报告类知识库文档（文件名本身含外单位全称与故障年月）经 manuals/materials 检索路以 `decision=used` 注入 10+ 节 Prompt（如 6.2 节 chunk `e39a6365`）；`foreign_names` 检测与 `history_excluded` 排他只覆盖 history 路，materials/manuals 路未套用同等外实体拦截。
- `knowledge_anonymize.anonymize_selected` 的 `scrub_names` 仅剥离「由当前选中切片文档标题派生的专名变体」（`doc_title_variants` 产出的是完整标题/紧凑标题，不含「省市+机构后缀」子串实体），切片正文内的外单位全称与历史具体日期（`202X年X月X日`）原样喂给模型 → 模型照抄直出。

### 2. 模板拼接与叠词病句来源

- 6.1 节拼贴残迹 `巡检执行：**每年；2小时内到达现场；巡检执行：**按照既定巡检计划…`：当前 `SECTION_SYSTEM_V2` 主动鼓励「加粗主题词领起的完整论述段（如 **巡检执行：**……）」模具；企业资料切片中存在浓缩序列化句式（`巡检执行：每年…；故障应急：…2小时内到场…`），模型写作时把资料句式碎片拼进正文再接续自写段落；生成后链路无确定性去重/去拼贴清洗。
- 5.2 节首句「服务团队团队具备扎实的系统运维服务经验」（导出 docx 中复现）为模型叠词病句，同样无后置清洗拦截。

### 3. `trailing_incomplete_word` 误杀与样表穿透代码路径

- `technical_clause_cleaning.py` 的 `_TRAILING_INCOMPLETE_WORD = re.compile(r"(?:不|未|和|及|或|且|并|所|按|向|由|对|将|被|使|提|时)\s*$")`：孤「时」本意拦截「……时」残句，但「一般故障恢复时间不超过2小时」「严重故障解决时间不超过24小时」（page 43、star=true）以「小时」收尾，末尾「时」字误中 → `clause_fragment=true`、`fragment_reason=trailing_incomplete_word`、`requirement_scope=fragment_filtered`。
- 第 64 页（投标文件格式/示例填写样表区）`驻场人数：不少于3人`、`故障响应时间：30分钟内响应，2小时内到场`、`项目经理须具备信息系统项目管理师或PMP证书` 经模型抽取（`extract_source=model`、`section_kind=spec`）成为 technical + star 条款；解析链路没有任何「格式/样表区」识别与占位数值拦截 → `3人/30分钟` 与正文正式事实（12人/8人、2小时/24小时）冲突，触发跨章混比。

### 4. 核验误报精确位置

- 人数混比 23 条：`metric_slots.headcount_slots` 把 ①节标题序号（`5 人员配置与团队实力` 的 5）、②子集人数（`4名高级运维工程师`、`具备…资质的人员合计达9人`、`系统管理员（2人）`、`至少2名驻场工程师在岗`）误归 `total_team_size`/`onsite_staff_count`；`technical_verifier.verify_sections` 跨节互查于是对自洽的 12人/8人刷出「4、9」「2、3」冲突。
- SLA 混比 24 条：扁平 `_CROSS_METRICS` 关键词路径（`_metric_commitments`）不分维度/严重度/语境，把 `7×24小时故障响应` 服务窗口、`24小时内响应并更换人员` 人员更换时限、`响应时间不超过2/4小时` 等不同口径数字扔进同一标签互比；槽位路径另有 `修复记录表 ≥180天` 记录留存误抓为 recovery（259200minute）、`4分满分响应能力` 误抓为 response（4minute）。注：快照中亦有真阳性混入（模型从资料切片抄来 8小时/15分钟/30分钟/4小时分级 SLA），由 Commit 2 写作侧根治。
- `统信` 1 条：`technical_fact_prefill.find_stack_terms` 的别名边界只排 ASCII（`(?<![A-Za-z0-9])`），`系统信息` 中的「统信」子串误中。
- 内部标签 8 条：`technical_verifier._leak_warnings` 把业务合法用词（`运维知识库`/`纳入知识库`/`知识库文档`）一律当内部标签残留。
- 跨行业词 8 条：`工单`（ITSM 标准词汇）被 `industry_profile.foreign_domain_terms` 当跨行业残留。

## 二、本轮验证执行记录

进行中。实施完成后登记：新增 `tests/backend/test_iss079_*.py` 与受影响套件实跑结果、`smoke_t06.py`、`export_openapi.py --check`、治理门禁、`git diff --check` 与离线快照对照指标。

## 三、未覆盖范围

- 真实招标文件全量重生成与生产重部署不在本轮范围；本地单测与离线对照不代表生产达标。
