为什么有这个文件：记录 BE-ISS084-T01（PR-1 评分五件套层级树 + 形式模板语义分流 + 评分 2 尾项）的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：评分表细分层级过去扁平吞并、商务/价格评分行解析即丢导致卷首评标索引拿不到全量清单、评分备注里的承诺函/盖章硬约束无人桥接、格式区样表靠固定表名硬匹配跨项目即失效。

# BE-ISS084-T01 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-T01 |
| 代码解释 | [BE-ISS084-T01](../code/BE-ISS084-T01.md) |
| 验收 | 定稿 §3.1/§3.2/§3.3 落地；新增 2 套 80 例合成测试全绿；§7.3 PR-1 定向门禁 104 例全绿；OpenAPI 零漂移、治理检查、治理测试、`git diff --check` 实跑通过；受影响回归另记录 5 例设计内语义更替与 2 例并行工作区交叉污染排除，详见[验证记录](../testing/iss084-t01-verification.md) |
| 项目进度 | PR-1 本地实现与验证完成，最高 in-review；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T01 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务卡 | [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t01) |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |
| 实际修改 | `domain/scoring_table.py`（五件套层级树 + 评分 2 尾项）、`domain/form_template_extract.py`（新增，形式模板语义提取三源合一）、`domain/technical_clause_extract.py`（分卷同源去重 + 五件套上行 + 评分备注桥接）、`domain/technical_digest.py`（S 组五件套 + 结构证据优先 + S 编号回填）、`domain/tender_orchestrator.py`（事务外形式提取接线） |
| 验收证据 | 见[验证记录](../testing/iss084-t01-verification.md) |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |

## 关联与状态

- 日期：2026-12-22；里程碑：ISSUE-084 Wave 1 PR-1；分支 `feat/iss-084-pr1-scoring-tree-and-form-templates`，基线 `origin/main @ f12126a`（PR #81 合入后）
- 本地验收状态：通过；合入/发布状态：未合入、未发布
- 文件互斥遵守：未触碰 `workflow_schemas.py`/`demo-v1.json`/`types.ts`/`DOCUMENT_INDEX.md`/`TASK_BOARD.md`/`PROJECT_STATUS.md`/`issues/*`/`workflow_orchestrator.py`/`frozen_error_codes.py`/`infra/ragflow_client.py`；未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`

## 完成内容

### 1. 评分表五件套层级树（§3.1，`domain/scoring_table.py`）

1. `parse_criteria_hierarchy`：单格内嵌层级子项解析，支持四族同级递增序号——A 族`（一）（二）`、B 族`（1）（2）`、C 族`①②③`、D 族`1、`/`1. `；连续递增守卫要求序号自成环（1 起连续 +1），`1.5倍`/`2.2.4条`/`7×24`/跳号引用等数值与条号零误拆。
2. `build_scoring_five_pack`：提取 `parent_summary`（首序号前总述）、`sub_items`（含内嵌小分，支持`（N分）`/`N-M分`/`得N分`三形态）、`required_phrases`（并列宾语+子项标题，剔除打分套话与评审动作词尾）、`remarks_constraints`（承诺函/盖章/第三方报告，含 `zero_score_if_missing`）、`cross_references`（详见第X章第Y节/附件N）、`evidence_format`（举证形式枚举）、`grading_rubric`（tiered/deduction/zero_redlines/mixed/flat，含`缺项/漏项…不得分`归零形态）。
3. 五件套经 `annotate_scoring_row` 对所有列解析行自动补齐；`ensure_five_pack_extra`/`five_pack_fields` 向状态机/模型兜底来源行同源补齐，空缺互补绝不覆盖显式值。

### 2. PR #80 评分 2 尾项收口（§3.2）

1. 尾项 #1：`normalize_scoring_rows` 去重键升级为 `(row.volume, _scoring_item_key(row.item), row.score)`；`parse_scoring_tables` 不再解析即丢商务/价格评分行，携带准确 `row.volume` 完整保留（卷首《评标索引表》可见技术+商务+价格全量清单），技术挂载仍由 `technical_scope.scoring_volume_allows_mount` 统一拦截；审计计数更名 `non_technical_rows` 并保留 `skipped_business` 兼容别名。`technical_clause_extract` 状态机合并、评分行落库去重（一键多行索引）均增加分卷同源判断：技术部分`团队配置（4分）`与商务部分`团队配置（4分）`各自独立成行，绝不合并互吞。
2. 尾项 #2：`row.part_name = part_context` 显式落行并拼合 `part_context·category`；`scoring_volume()` 置顶判断 `part_name`（商务部分→business、价格部分→price），带「服务保障/综合实力」等中性细分类别词的商务行 100% 锁定 business，绝不漂入技术卷；`_remember_scoring` 与 `technical_digest.scoring_volume_for_row` 推断链全程补传 `part_name`。

### 3. 形式要求与格式模板语义提取（§3.3，新增 `domain/form_template_extract.py`）

1. 三源合一：源 A 复用 `format_zone_offsets(pages)` 精确切出格式区文本与管道表（格式区只做形式要求分流提取，技术矩阵/事实表屏蔽口径不变，互不污染）；源 B 扫描格式区外签署盖章/份数/电子版/第三方交付指令段；源 C 汇入评分备注 `remarks_constraints`。
2. 零表名依赖结构识别：`classify_table_columns` 列语义角色映射（seq/clause_no/tender_req/bid_response/deviation_status/section_page_ref/remark/custom，复合词按特异性优先裁决）；`deviation_table` 通用判定 = tender_req（或 clause_no）+ bid_response + deviation_status（或表注正负偏离/逐条响应规则），《应答表》《附件五》与无标题表一视同仁；≥2 业务属性列且无偏离列 → `structured_form`；`detect_letter_structure` 信函四要素（致送称呼/第一人称承诺引导/特此承诺结语/签署盖章块）命中 ≥2 判 `commitment_letter`，授权委托书剔除、投标函归商务卷。
3. 签署/份数/电子版/第三方交付提取器：`every_page_seal`/`paging_seal`/公章/法代签字/正副本份数、U盘介质+PDF/Word 格式+纸质一致性、检测报告/公证书/原厂授权交付指令。
4. `fill_rules` 填写规则字面值与覆盖范围（`all` 逐条全填 / `deviations_only` 仅填偏离）确定性抽取。
5. LLM 轻量精修：`tender_orchestrator.parse` 事务外（与 `extract_with_model` 同级）单次批量调用，`EXTRACT_CALL` 关闭思考、`json_mode=True`；只覆盖合法枚举值，严禁新增/删除模板；无模型或输出不可解析时 100% 确定性结构分类兜底，`form_extract_audit` 显式落盘绝不吞错。
6. `merge_form_requirements` 按 `template_id`（genre+标题+列头内容寻址哈希）幂等并入 `workflow["form_requirements"]`，跨文件/跨重解析零重复。

### 4. 闭环桥接与清单传播

1. `apply_technical_extract` 内 `sync_scoring_remark_forms`：评分备注承诺函/盖章/第三方报告约束自动注册 `form_requirements`（`origin="scoring_remark"`，记录 `_linked_scoring_keys`）。
2. `build_digest` 评分 S 组携带五件套（同组多行空缺互补）；建成后 `link_scoring_form_ids` 把评分项名回填为 digest S 编号，`linked_scoring_ids` 形成「评分备注 → 形式库 → 蓝图排节 → 红线台核验」闭环；回填异常显式落 `form_extract_audit.link_scoring_error` 不阻塞主链路。
3. `technical_digest._rows`：评分行 `scoring_volume` 结构证据优先于关键词清洗——评分标准中 merely 提及「须提供承诺函」的技术评分行不再被误判 `non_technical(commitment)` 而丢失 S 编号（残句 fragment 拦截不受影响）。

## 影响面核查（PRD/ROADMAP/ARCHITECTURE/Issue 对齐）

- OpenAPI 契约零新增零漂移：PR-0 已冻结 `form_requirements` 等可选字段，本卡只生产数据，不改 schema；`export_openapi.py --check` 实跑一致。
- 前端无改动：本卡纯后端抽取层；`deviation_renderer`（PR-3 范围）已按鸭子类型消费 `form_requirements`，本卡落地后其形式库优先路径自动生效。
- 无数据库迁移：`form_requirements`/`sub_items` 等均为 workflow JSON 读时补默认字段。
- 安全红线：全流程无公网调用；LLM 精修走既有本地模型 `EXTRACT_CALL` 通道；无真实客户专名、无样本硬编码、无固定表名匹配（`test_no_synthetic_proper_nouns_in_production_code` 通过）。

## 已知局限与后续

1. **5 例旧语义测试设计内更替**：`test_iss076_review_closeout.py` 中 5 例断言商务评分行「解析即丢」（`rows == []`/`rows == [("运维方案", 20.0)]`），与定稿 §3.2「保留非技术评分行」直接冲突，按设计失败；这些文件不在本卡文件互斥清单内，未改动。建议登记后续微任务将其断言升级为 volume 语义（`row.volume == "business"`）后纳入 PR-4/PR-5 收口。逐例证据见验证记录。
2. **挂载层承诺函关键词误判（既存，非本卡引入）**：`technical_clause_cleaning` 把评分标准提及「承诺函」的评分行标 `non_technical(commitment)` 后，`is_mount_candidate` 会拦截其技术挂载。本卡已在 digest 层修复 S 编号丢失；挂载层文件（`technical_clause_cleaning.py`/`technical_scope.py`）不在任何 Wave 1 智能体独占清单内，未改动，建议 Wave 2 立项裁决。
3. 真实 RAGFlow/内网 Qwen/MySQL 未覆盖：LLM 精修以模型替身验证协议正确性，真机指标留 `.17` 三行业终验（§7.4）。
