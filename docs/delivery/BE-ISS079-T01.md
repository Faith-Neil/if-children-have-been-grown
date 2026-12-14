为什么有这个文件：记录 BE-ISS079-T01（解析净化、去 AI 味写作架构升级与导出质检加固）的实际完成内容、验收证据与同步状态。

它解决什么问题：避免把三笔提交、Review 封板修复与验收结果散落在 Issue、任务卡和验证记录里无法对照。

# BE-ISS079-T01：解析净化、去 AI 味写作架构升级与导出质检加固交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS079-T01 |
| 代码解释 | [代码说明](../code/BE-ISS079-T01.md) |
| 验收 | 本地门禁已实跑通过；AC-01～AC-10 逐项证据见下文与[验证记录](../testing/iss079-writing-quality-deai-sanitization-2026-12-11.md) |
| 项目进度 | 任务保持 in-review；三笔功能提交 + 文档登记提交 + 一笔 Review 清零/门禁封板提交已完成，未建议直接 done |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-12-11 登记并实施；[ISSUE-079](../../issues/ISSUE-079.md)；[任务卡](../tasks/ISS079-WRITING-QUALITY-DEAI-SANITIZATION.md#be-iss079-t01)
- 分支、提交、PR：分支 `feat/iss-079-writing-quality-de-ai-and-sanitization`；PR #72 未合并。功能提交为 `b84e577`（解析净化与防穿透）、`c185dc2`（写作引擎升级）、`97b1a2c`（导出与核验纠偏），`ef96087` 补登记验证记录；本交付随最后一笔 Review 清零封板提交同步。
- 本地验收状态：通过本轮列明的后端定向套件、冒烟、OpenAPI、治理检查、治理测试与 `git diff --check`；未做真实生产全量重生成。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

### 1. 三笔功能提交已落地

1. **解析净化与防穿透**：廉洁、资格、商务、程序类条款稳定分流；修复以「X小时/X分钟」结尾的 SLA 条款被 `trailing_incomplete_word` 误杀；识别格式/样表区；评分路径接入客观/报价过滤；知识库切片匿名化剥离外单位实体与历史具体日期。
2. **写作引擎升级**：注入 `other_outline` 与核心事实归属提示；按评分权重差异化篇幅预算；新增离线 `industry_writing_guide.py`；Prompt 禁用星号冒号模具、八股套话、假人名和假业绩；新增 `text_humanizer.py` 做生成后确定性去痕；三类结构化占位符保留人工补齐入口。
3. **导出与核验纠偏**：导出清洗字面星号并保留 `7*24` 乘号语义；核验器降低人数/SLA/巡检/统信/内部标签/跨行业词误报。

### 2. 本封板提交清零 Devin Review 5 个真实 Bug

1. **目录行不触发格式样表区**：`technical_clause_extract.py` 只在独立成行的正式格式附录标题开启区域；含目录引导符或尾部页码的 `第六章 投标文件格式…………64` 一律拒绝。回归证据：`test_toc_format_line_does_not_open_zone_and_real_sla_survives`。
2. **格式样表区精确到逐页字符区间**：`format_zone_offsets` 改为逐页 `(start, end)` 区间列表，支持同页多次开闭和跨页延续；`quote_in_format_zone` 与 `technical_fact_prefill._strip_format_zones` 按精确区间判断/剔除，保留同页区间前后正文。回归证据：`test_same_page_zone_close_preserves_later_requirement_and_fact_prefill`、`test_same_page_multiple_format_zones_do_not_leak_into_following_pages`。
3. **混合技术/程序条款不被程序类误吞**：`technical_clause_cleaning.py` 仅在程序/报价句同时承载投标人侧可执行技术义务（故障恢复、响应时限、巡检、备份等）时保留为技术条款；纯总价包干/程序句仍归 `non_technical`。回归证据：`test_mixed_procedure_technical_obligation_not_swallowed` 与既有纯程序分流测试。
4. **真实合规承诺不被 humanizer 整句删除**：`text_humanizer.py` 不再把 `本项目严格遵循……` 一律删除；含等保等级、ITSS/ITIL、ISO/IEC/GB 编号、法规名称或量化 SLA 的实质承诺原样保留，纯空洞套话仍清洗。回归证据：`test_humanizer_preserves_substantive_compliance_opener`、`test_humanizer_still_removes_empty_compliance_opener`。
5. **主观人员评分项不被客观项误杀**：`scoring_table.py` 仅当人员类评分细则同时存在量化指标（人数/证书/社保/年限）与确定性计分规则（得 X 分/每提供……得 X 分/最高 X 分/得满分）且无「酌情、横向对比、合理性」等主观评审词时，才判为客观项。回归证据：`test_objective_personnel_criteria_filtered`。

### 3. 本封板提交补齐轻量防造假核验

`technical_verifier.py` 新增只提示、不篡改正文的核验：

- 典型 AI 占位姓名（张伟、李娜、王磊、陈婷、张三、李四、王五等）出现在人员配置、拟派人员、项目经理或人员表语境时，输出「疑似 AI 占位假人名」人工复核 warning；
- 含具体年份的过往客户战绩句式（曾为/已为/承接/中标/完成验收/向某机构提供运维等）在招标原文、技术规范、事实表或项目材料字段中找不到同一年份及组织/内容佐证时，输出「疑似虚构过往战绩」人工复核 warning；
- `[表格占位符：类型=人员配置表…]` 不误报；项目材料中有明确年份与内容佐证的战绩句式不误报。回归证据：`test_verifier_warns_fake_person_name_and_unsupported_year_achievement`、`test_verifier_structured_placeholder_and_material_supported_achievement_not_false_positive`。

### 4. 门禁回归附带修复

补跑受影响存量套件时发现两处前序提交遗留的测试红灯，已在本封板中一并修复：

- `SECTION_SYSTEM_V2` 防造假红线补回「历史合同名称」准确措辞，恢复既有事实红线断言；
- Prompt 预算裁剪顺序把静态「行业写作指南」列为最先让位块，避免通用辅助材料在紧预算下挤掉「招标原文要点」。

### 5. 本轮实际修改文件

- 生产代码：`backend/bid-core/icg/domain/technical_clause_extract.py`、`technical_fact_prefill.py`、`technical_clause_cleaning.py`、`text_humanizer.py`、`scoring_table.py`、`technical_verifier.py`、`technical_section_prompt.py`
- 回归测试：`tests/backend/test_iss079_parse_sanitization.py`、`test_iss079_writing_engine.py`、`test_iss079_export_verify.py`
- 文档：本交付文档、[代码说明](../code/BE-ISS079-T01.md)、[验证记录](../testing/iss079-writing-quality-deai-sanitization-2026-12-11.md)，并同步架构、项目状态与索引描述。

未触碰冻结面 `knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py` 与 `technical_rag.py` 检索阶梯；未新增真实客户/项目专名；未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。

## 代码解释

见[代码说明](../code/BE-ISS079-T01.md)。

## 验收结果

| AC | 本地验收结论 | 证据与边界 |
|---|---|---|
| AC-01 | 通过（本地） | 清洗/分流与 SLA 残句测试在 ISSUE-079 套件通过；不代表生产全文重生成 |
| AC-02 | 通过（本地） | 目录行拒开样表区、逐页精确区间、同页关闭后事实保留均有回归测试 |
| AC-03 | 通过（本地） | 客观人员/业绩/报价过滤与 ISSUE-076～078 评分回归 255 项通过；跨列交错表逻辑沿用前序提交，本轮未扩大改动 |
| AC-04 | 通过（本地） | 外单位/历史日期匿名化对抗测试在 ISSUE-079 套件通过 |
| AC-05 | 通过（本地） | `other_outline` 注入与归属提示测试通过；真实模型是否完全遵医嘱仍需全量重生成验证 |
| AC-06 | 通过（本地） | 分值加权字数、离线行业指南、Section Brief 相关测试通过 |
| AC-07 | 通过（本地） | Prompt 禁星号模具、禁八股、结构化占位符与假人名红线测试通过 |
| AC-08 | 通过（本地） | humanizer 拼贴去重、叠词、占位、星号标题、事实保留及合规承诺保留测试通过 |
| AC-09 | 通过（本地） | 导出星号清洗、核验脱敏和新增防造假 warning 测试通过；未做生产 Word 全量人工目检 |
| AC-10 | 通过（本地） | 255 项 ISS076～079/digest 定向回归、144 项清洗/评分/写作/核验/导出受影响套件、冒烟、OpenAPI、治理与 diff 门禁均实跑通过；明细见验证记录 |

## 项目进度

当前任务 BE-ISS079-T01 为本轮唯一实施卡；前序 ISSUE-076～078 均保持 in-review 未改状态。阻塞：无。下一任务：按签署流程等待 QA/PD/PM 复核；本任务最高 in-review，不建议绕过签署直接标 done。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响；缺陷修复与写作质量升级不改变产品范围、角色或验收口径 |
| ROADMAP | 无影响；不改变阶段、依赖或发布顺序 |
| ARCHITECTURE | 已补记 ISSUE-079 写作/解析/导出链路和新增领域模块 |
| Issue 看板/详情 | ISSUE-079 保持 in-review；未改 ISSUE-073～078 状态 |
| TASK_BOARD / PROJECT_STATUS | TASK_BOARD 已为 in-review；PROJECT_STATUS 已补记本轮封板证据 |
| DOCUMENT_INDEX | D-1261～D-1265 已登记；本轮仅更新文档内容并同步索引描述 |

## 风险与后续

本地单测、离线套件与冒烟不代表真实招标文件全量重生成已经达标；生产重生成须待 PR 合入、重新部署后按门禁执行。防造假核验是轻量确定性提示，不证明人员或业绩真实，也不替代人工资质审查。本任务最高 in-review，建议 PM 在 QA/PD 签署后再决定是否标 done。

## 2026-12-14 最终 Review 收口追加

在 `1179a1b` 基础上追加最后一笔精准收口，清零本轮 6 项缺陷，任务仍为 in-review：

1. humanizer 模板去重只从行首或句读边界提取完整标签并逐表格单元格处理，`一级响应时限/二级响应时限` 不再被公共后缀误并；真实重复拼贴仍清洗。
2. 所有套话开头规则接入实质内容保护：能量化拆分则仅剥离套话前缀，含 SLA/标准/可执行技术义务且无法拆分时保留整句。
3. 具名 `[待人工补充：...]` 缺口在句中、段尾、独立行均保留，仅清理空标签或字面 `具体项` 模板占位。
4. 模型抽取输入统一经 `mask_format_zones` 等长空白掩蔽样表区，覆盖事务外预跑与直接调用路径，防止示例 SLA/驻场人数进入 `absorb_model_facts` 并覆盖最终 `global_fact_sheet`。
5. `quote_in_format_zone` 改为完整引文/去空白全文精确消歧；只有全部命中均在样表区内才排除，区内外歧义时保守保留正式条款。
6. `procedure` 混合义务豁免扩展至迁移、割接、部署、安装调试、调优、升级、培训、文档交付、验收等乙方技术交付动作。

本轮新增端到端回归：正文 `30分钟内响应`、末尾样表 `15分钟内响应` 时，经模型预跑、`apply_technical_extract`、`absorb_model_facts` 与全局事实表构建后，`sla_response` 保持 `30分钟`。定向套件与门禁实跑结果见[验证记录](../testing/iss079-writing-quality-deai-sanitization-2026-12-11.md)；仍未做生产全量重生成，不建议绕过 QA/PD/PM 签署直接标 done。
