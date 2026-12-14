为什么有这个文件：记录 ISSUE-079 的只读溯源结论、验证方式、通过/失败项与未覆盖范围。

它解决什么问题：把真机验收快照证据、四项溯源结论与全套门禁实跑结果集中存档，供 QA/PD/PM 复核对照。

# ISSUE-079 验证记录（2026-12-11）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-079](../../issues/ISSUE-079.md) |
| 任务 | [BE-ISS079-T01](../tasks/ISS079-WRITING-QUALITY-DEAI-SANITIZATION.md#be-iss079-t01) |
| 基线 | origin/main @ 327728a（PR #71 合入后） |
| 证据输入 | 本机 `C:\tmp\icg-validation-327728a\`（生成后快照、解析后快照、导出 docx、扫查报告；只读，不入库） |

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

### 1. Review 清零回归测试映射

| Review 问题 | 回归证据 | 结果 |
|---|---|---|
| 目录行误触发格式样表区 | `test_toc_format_line_does_not_open_zone_and_real_sla_survives` | 通过；目录页 `第六章 投标文件格式…………64` 不开区，后续真实 `30分钟内响应` 保留 |
| 样表区页粒度误删同页正文 | `test_same_page_zone_close_preserves_later_requirement_and_fact_prefill`、`test_same_page_multiple_format_zones_do_not_leak_into_following_pages` | 通过；同页关闭后的 4 小时恢复要求进入条款与事实预填，后续页不错误维持样表状态 |
| 混合技术/程序条款被 `procedure` 误吞 | `test_mixed_procedure_technical_obligation_not_swallowed` 及既有纯程序分流测试 | 通过；`2小时内完成故障恢复` 混合句保留技术属性，纯总价包干句仍归 `non_technical` |
| humanizer 删除真实合规承诺 | `test_humanizer_preserves_substantive_compliance_opener`、`test_humanizer_still_removes_empty_compliance_opener` | 通过；`等保三级` 承诺完整保留，空洞套话仍清洗 |
| 主观人员评分项被客观项误杀 | `test_objective_personnel_criteria_filtered` | 通过；`酌情评分` 保留为技术评分项，`4人以上且经验1年以上得4分` 仍判客观项拒绝 |

### 2. 轻量防造假核验验证

- `test_verifier_warns_fake_person_name_and_unsupported_year_achievement`：人员配置语境中的典型合成姓名、无材料佐证的具体年份客户战绩均输出人工复核 warning。
- `test_verifier_structured_placeholder_and_material_supported_achievement_not_false_positive`：`[表格占位符：类型=人员配置表…]` 不误报；项目材料中存在同年份且内容相近佐证的战绩句式不误报。
- 核验只追加 warning，不篡改正文、不阻断导出。

### 3. 门禁实跑结果

| 门禁 | 实跑结果 |
|---|---|
| ISSUE-079 + ISSUE-076/077/078 + digest 定向套件 | `255 passed in 7.28s`，0 failed |
| 清洗/评分/写作/核验/导出受影响存量套件 | `144 passed, 8 skipped in 136.37s`，0 failed；skip 为既有真实外部依赖门控 |
| `python backend/bid-core/smoke_t06.py` | exit 0，`passed: true`；双卷下载、正文一致性、权限隔离、stale 导出语义均通过 |
| `python backend/bid-core/export_openapi.py --check` | exit 0；OpenAPI 契约与运行中 FastAPI 应用一致 |
| `node scripts/check-project-governance.cjs` | exit 0；治理检查通过 |
| `node --test tests/governance/*.test.cjs tests/prototype/*.test.cjs tests/workspace-sync/*.test.cjs` | `pass 28 / fail 0` |
| `git diff --check` | exit 0；无空白/冲突标记问题 |

补充全量后端观察：本地额外执行 `python -m pytest tests/backend -q` 结果为 `2090 passed, 58 skipped, 1 failed`。唯一失败是既有 `tests/backend/test_selection_rewrite.py::test_variables_must_survive_and_new_ones_are_rejected`；该测试单独复跑 `1 passed in 6.40s`，且本轮改动不触及选区改写链路，初步判断为全量顺序/并发环境相关的既有不稳定项，未作为 ISSUE-079 受影响套件失败掩盖或改写。PR 原 backend CI 在封板前仅失败 `test_iss066...prompt_has_redlines` 与 `test_iss068...tender_drop...` 两项，二者已在本轮修复并定向复测通过。

### 4. 补跑发现的既有红灯与处理

补跑受影响存量套件时发现两条前序提交遗留红灯，已在封板提交修复并复测通过：

1. `test_product_intro_is_suppressed_for_irrelevant_sections_and_prompt_has_redlines`：`SECTION_SYSTEM_V2` 防造假红线缺少旧断言要求的「历史合同名称」准确措辞，已补回；
2. `test_history_alias_floor_runs_before_tender_drop_through_build_prompt`：静态行业写作指南未纳入裁剪让位顺序，紧预算下挤掉「招标原文要点」，已将通用行业指南列为最先让位块。

### 5. 本地验证边界

- 本轮验证使用合成样例与既有回归夹具，不包含真实客户原件，不写入生产库。
- 未执行真实招标文件全量重生成，未重启生产服务，未做生产 Word 全量人工目检。
- 防造假核验是轻量确定性提示：能提示高风险占位人名和无佐证年份战绩，不能证明人员/业绩真实，也不能覆盖所有虚构手法。

## 三、未覆盖范围

- 真实招标文件全量重生成与生产重部署不在本轮范围；本地单测与离线对照不代表生产达标。
- 跨列交错表首项 OCR 切碎逻辑按用户要求本轮不再扩大改动，沿用前序提交与既有回归覆盖。

## 四、2026-12-14 最终 Review 收口验证

| 缺陷 | 回归证据 | 结果 |
|---|---|---|
| 模板去重破坏分级响应标签 | `test_humanizer_preserves_tiered_response_labels`、`test_humanizer_removes_real_duplicate_collage_after_boundary` | 通过 |
| 套话开头误删 SLA/技术承诺 | `test_humanizer_preserves_sla_after_opening_cliche`、`test_humanizer_removes_empty_opening_cliche` | 通过 |
| 具名人工补充缺口被静默抹掉 | `test_humanizer_preserves_named_manual_gap_but_removes_generic_placeholder` | 通过 |
| 样表模型抽取值覆盖最终事实表 | `test_model_extract_masks_format_zone_and_global_fact_sheet_keeps_formal_sla` | 通过；最终 `global_fact_sheet.sla_response` 为 `30分钟`，非样表 `15分钟` |
| 短前缀误判同页正式条款 | `test_quote_zone_ambiguous_shared_prefix_preserves_formal_clause` | 通过；正式 `30分钟` 保留，样表 `15分钟` 排除 |
| 包干措辞吞掉迁移/验收义务 | `test_procedure_lump_sum_preserves_migration_acceptance_obligation` | 通过；混合迁移验收条款保留技术侧，纯程序包干仍分流 |

本轮门禁实跑：ISSUE-076～079、digest、清洗、写作、事实与 Prompt 定向套件 `357 passed in 30.94s`；模型抽取/核验/导出/事实受影响套件 `104 passed, 8 skipped in 90.86s`；`smoke_t06.py` exit 0 且 `passed=true`；`export_openapi.py --check` exit 0；`node scripts/check-project-governance.cjs` exit 0；`node --test tests/governance/*.test.cjs` `pass 12 / fail 0`；`git diff --check` exit 0。未执行真实生产全量重生成与上线复验。

## 五、2026-12-14 追加 Review 微调验证（7cc1f57 后）

| 缺陷 | 最小修复 | 回归证据 | 结果 |
|---|---|---|---|
| 模板去重误截断 `HH:MM` 时刻与 IPv6 地址 | 重复引导标签必须包含中文字符；无中文的冒号分段不参与去重 | `test_humanizer_preserves_times_and_ipv6_addresses` | 通过；`22:30` 与两个 `2001:` 开头 IPv6 地址完整保留，既有中文重复拼贴测试仍通过 |
| 裁剪套话时前缀本身含 ISO/SLA 承诺 | 拆分逗号/分号前先检查待删前缀，前缀含实质承诺则整句保留 | `test_humanizer_preserves_substantive_prefix_before_separator` | 通过；`ISO 27001` 与 `2小时内恢复` 同时保留 |
| 「无效投标 / 投标无效」红线漏补录 | 规则侧废标捕获词覆盖无效投标表述；不增加额外模型调用 | `test_invalid_bid_rejection_captured_from_raw_appendix_without_sample_sla_leak` | 通过；正式无效投标红线进入废标清单，样表 `15分钟` 不进入技术条款或全局事实表 |
| 全/半角括号差异导致样表示例分值漏拦 | `quote_in_format_zone` 对常见全/半角标点做等长归一化，并对确定性评分行统一套用样表区过滤 | `test_format_zone_scoring_sample_halfwidth_parentheses_filtered` | 通过；`(5分)` 示例被过滤，区外正式 10 分评分项保留 |
| `XX费用` 误触发混合技术义务豁免 | 豁免判断前剔除「培训/部署/迁移/升级等费用、价款、报价、成本、经费」结算名词 | `test_procedure_exemption_ignores_delivery_cost_nouns` | 通过；培训费用结算归 `procedure`，完成系统培训混合句保留技术侧 |

本轮定向验证：新增 5 项微调测试 `5 passed in 1.06s`；ISSUE-076～079 与 digest 定向套件 `268 passed in 8.27s`；事实/核验/导出受影响套件 `60 passed, 8 skipped in 125.69s`（skip 为既有外部依赖门控）。工程门禁：`python backend/bid-core/smoke_t06.py` exit 0 且 `passed=true`；`python backend/bid-core/export_openapi.py --check` exit 0；`node --test tests/governance/*.test.cjs` `pass 12 / fail 0`。治理检查与 `git diff --check` 在文档落盘后最终执行。本轮仍未执行真实生产全量重生成与上线复验，任务状态保持 `in-review`。
