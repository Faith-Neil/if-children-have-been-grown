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

1. **5 例旧语义测试设计内更替（封板轮已闭环）**：首轮如实声明后，PM 拍板授权封板轮最小化更新该文件——5 例断言已升级为定稿 §3.2 volume 语义（行保留 + `volume` 归属断言），`test_iss076_review_closeout.py` 79/79 全绿，CI 红叉根因消除。逐例证据见验证记录第六节。
2. **挂载层承诺函关键词误判（既存，非本卡引入）**：`technical_clause_cleaning` 把评分标准提及「承诺函」的评分行标 `non_technical(commitment)` 后，`is_mount_candidate` 会拦截其技术挂载。本卡已在 digest 层修复 S 编号丢失；挂载层文件（`technical_clause_cleaning.py`/`technical_scope.py`）不在任何 Wave 1 智能体独占清单内，未改动，建议 Wave 2 立项裁决。
3. 真实 RAGFlow/内网 Qwen/MySQL 未覆盖：LLM 精修以模型替身验证协议正确性，真机指标留 `.17` 三行业终验（§7.4）。

## 封板轮（2026-12-22，PR #83 审查闭环）

PM 拍板采用选项 1，授权最小化更新 `tests/backend/test_iss076_review_closeout.py` 与 `backend/bid-core/icg/domain/parse_postprocess.py`（仅限评分行后处理分组纳入 `scoring_volume`），一次性清零 CI 5 例断言与本轮 Devin Review 7 个真实缺陷。除两处授权文件外仅改动本卡独占文件；封板工作在独立 `git worktree`（`b4d52d4` 干净检出）执行，与并行会话共享工作区完全隔离，杜绝交叉污染。

### 封板修复清单（8 项，逐项回归测试锁定）

1. **CI 断言升级**：`test_iss076_review_closeout.py` 5 例升级为 volume 语义（商务行保留且 `volume=="business"`、技术行 `=="technical"`、离开分区恢复内容推断），文件 79/79 全绿。
2. **`plan_merges` 分卷分组（P0）**：候选对循环拦截——双方均带 `scoring_volume` 且不同即跳过合并与建议；集成回归：提取 + `after_extraction` 后处理，技术与商务各一条 4 分「团队配置」→ 两条均保持有效、互不拒收；同卷重复去重语义不破坏。
3. **评分计数拆分（P0）**：`tender_orchestrator` 技术评分兜底跳过判定只统计 `volume=="technical"` 表行；`technical_clause_extract` 文件审计新增 `technical_scoring_rows`，`refresh_scoring_extract_gate` 缺失判定改用技术计数（存量审计回退全量，口径等价）。回归：有已识别商务评分表但零技术评分行 → 缺失门禁仍触发、商务行保留在库。
4. **形式库按来源文件存储重建（P0）**：`form_requirement_files` 逐文件桶 + `store_file_form_items`（重解析整桶替换，先于 `apply_technical_extract` 执行防冲掉源 C）+ `add_file_form_items`（评分备注并入）+ `rebuild_form_requirements`（仅未废止有效文件重建活跃库；按 `tender_files.order` 倒序合并，新版/补遗显式规则优先）；`refresh_scoring_extract_gate` 同一刷新时机挂钩重建，异常显式落审计。回归：旧版偏离表 deviations_only 被新版全量必答替代且移除旧模板 → 活跃库同步移除旧模板、`scope_mode` 采用新版 `all`。
5. **备注列显式映射（P0）**：`REMARK_HEADS`/`remark` 列角色（无论位于分值列前后）；`_row_from_cells` 备注只读本行显式格、不进跨行继承缓存、独立落 `ScoringRow.remarks`，绝不混入分值解析；`build_scoring_five_pack` 提取语料并入备注原文。回归：`评审因素|评分标准|备注|分值` 表头 + 「须提供承诺函，否则不得分」→ `remarks_constraints` 正确提取并注册进 `form_requirements`。
6. **同类型不同报告独立成项（P1）**：`_deliverable_subject` 提取归一化限定语主题（剥句首主语/动作词）纳入身份键。回归：「性能测试报告」与「可靠性测试报告」两条均保留；同一报告两处不同措辞提及去重为 1 条。
7. **多信函连续扫描（P1）**：遍历全部文本候选不提前 break，授权委托书类仅 `continue` 跳过（排除词族补齐「法定代表人授权/授权书」），整块回退按信函身份键去重。回归：空行分隔的「法定代表人授权书」+「交付承诺函」→ 授权书跳过、交付承诺函准确登记。
8. **`part_context` 先于首次 annotate 绑定（P1）**：`_row_from_cells` 新增 `part_context` 参数，行构造时先落 `part_name` 再 annotate。回归：商务部分下「价格评估」保持 `volume=="business"`，公式语义不再抢先粘成 price。

### 封板轮验收（实跑）

- 定向门禁五文件：**194 passed / 0 failed**；`export_openapi.py --check` 零漂移；`check-project-governance.cjs`、`node --test tests/governance`、 `git diff --check` 全部 exit 0。
- 广域影响面：解析/后处理批 14 套件 139 passed / 0 failed（`parse_postprocess` 共享基础设施重点抽查）；技术卷/编排批 9 套件 93 passed / 0 failed。
- 逐例证据与测试清单：`docs/testing/iss084-t01-verification.md` 第六节。

## rc3 Part 2 补充记录（2026-12-28）

清零评分卷别、OCR 评分项与截断折行三处上游回归。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
