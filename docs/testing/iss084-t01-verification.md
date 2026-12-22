为什么有这个文件：记录 BE-ISS084-T01（PR-1 评分五件套层级树 + 形式模板语义分流 + 评分 2 尾项）的真实验证命令、结果、覆盖范围与局限。

它解决什么问题：避免把静态演示或本地通过写成真实服务已实现；如实区分「设计内语义更替」「并行工作区交叉污染」与「本卡真实回归」。

# BE-ISS084-T01 验证记录

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务 | [BE-ISS084-T01](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t01) |
| 状态 | in-review |
| 日期 | 2026-12-22 |
| 分支/基线 | `feat/iss-084-pr1-scoring-tree-and-form-templates` @ `origin/main f12126a`（PR #81 合入后） |

## 一、§7.3 PR-1 定向门禁（实跑，全部通过）

| 命令 | 结果 |
|---|---|
| `python -m pytest -q tests/backend/test_iss084_scoring_five_pack.py tests/backend/test_iss084_form_template_extract.py tests/backend/test_iss083_scoring_volume.py tests/backend/test_iss076_identity_scoring.py` | **104 passed / 0 failed**（1.82s） |
| `python backend/bid-core/export_openapi.py --check` | exit 0：`[OK] OpenAPI contract (demo-v1.json) is 100% consistent`（零漂移，PR-0 契约冻结生效，本卡未改 schema） |
| `node scripts/check-project-governance.cjs` | exit 0：`治理检查通过：1107 份 Markdown、582 项任务、84 项 Issue` |
| `node --test tests/governance/*.test.cjs` | exit 0 |
| `git diff --check`（本卡 4 个改动文件） | exit 0，无空白错误 |

新增测试构成：`test_iss084_scoring_five_pack.py` 28 例（四族序号/防误拆守卫/五件套/2 尾项/端到端闭环/跨行业形态对照）；`test_iss084_form_template_extract.py` 52 例（列角色/拓扑判定/信函四要素/签署电子提取/三源端到端/幂等合并/备注桥接/LLM 精修/格式区隔离）。

## 二、受影响回归抽查（实跑，本卡 0 真实回归）

| 套件批 | 结果 |
|---|---|
| 解析/抽取批 16 套件（iss069/077/078/079/080/083digest/parse_jobs/technical_digest/tender_ground/tender_extraction/t22/t31 等） | 233 passed / 1 failed，唯一失败为交叉污染（见三.2） |
| 大纲/编排批 9 套件（iss082/response_plan/t28/t29/t32/workflow_orchestrator_modular/prerelease_hotfix/technical_sources/iss076_clause_mount） | 复跑 **188 passed / 0 failed**（首轮 187/188 中 1 例 `t32` 瞬态失败，孤立跑与整批复跑均通过，系并行会话写入途中的工作区瞬态） |
| `tests/backend/test_iss076_identity_scoring.py` | 7/7 全绿（含 `audit["skipped_business"] >= 1` 兼容别名断言） |

## 三、如实记录：非本卡回归的两类失败

### 1. 设计内语义更替：5 例（`test_iss076_review_closeout.py`）

定稿 §3.2 明确要求「`parse_scoring_tables` 不再在解析阶段直接丢弃商务/价格评分行……完整保留输出」，以下 5 例旧断言编码的是被定稿明确推翻的「解析即丢」语义，按设计失败：

| 用例 | 旧断言（已失效语义） | 新行为（定稿语义） |
|---|---|---|
| `test_structural_pending_part_is_inherited_by_new_independent_table_header` | `rows == [("运维方案", 20.0)]`（商务行被丢） | 商务行保留且 `volume="business"` |
| `test_standalone_part_label_switches_active_table_and_repeated_header_does_not_inherit_across_parts` | 同上 | 同上 |
| `test_business_title_parenthetical_technical_modifier_stays_business` | `rows == []` | 行保留，分区标签锁定 `volume="business"`，`part_name` 落行 |
| `test_part_label_inherited_by_different_layout_header_and_cleared_after_leaving_part` | `rows == [("运维方案", 20.0)]` | 商务行保留 |
| `test_same_partition_is_inherited_across_new_header_until_explicitly_changed` | `not rows` | 行保留 |

这些测试的语义意图（商务行不进技术卷）在新行为下依然成立——由 `technical_scope.scoring_volume_allows_mount`/`is_mount_candidate` 拦截技术挂载（本卡新测试 `test_mount_interception_blocks_business_rows` 已锁定），只是表示层从「行不存在」变为「行存在且 volume 正确」。**处置（已闭环）**：首轮因文件互斥未改动并如实声明；封板轮 PM 拍板授权最小化更新该文件，5 例断言已升级为 volume 语义（行保留 + `volume` 归属断言），`test_iss076_review_closeout.py` 79/79 全绿，CI 红叉根因消除——详见第六节封板轮验证。

### 2. 并行工作区交叉污染：2 例（与本卡无关，已排除）

本工作区为 Wave 1 多智能体共享工作区，含其他智能体未提交的在途修改（`technical_verifier.py`/`evidence_gate.py` 等，均属其他智能体独占文件）：

| 用例 | 归因证据 |
|---|---|
| `test_unbounded_sla_intervals_sort_and_format_without_typeerror`（review_closeout） | `verify_sections` 位于 `technical_verifier.py`（Agent D 独占文件，工作区 +80 行在途改动），与本卡改动文件零交集 |
| `test_certification_holder_is_clause_bound_and_partner_entity_specific`（iss083_pr80_seal） | `certification_hits` 位于 `evidence_gate.py`（Agent D 独占文件，工作区 +95 行在途改动），与本卡零交集 |

本卡 PR 只含本卡独占文件，CI 在干净合并树上不受这两例影响。

## 四、关键行为抽查证据（实跑截取）

1. 四族序号：`（一）（二）（三）`→A 族 3 子项；`（1）（2）（3）`→B 族；`①②③`→C 族；`1、`与`1. `（空格变体）→D 族；`1.5倍`/`2.2.4条`/`7×24`/跳号`(1)(3)(5)`全部零误拆。
2. 双分部同名：`技术部分 团队配置(4分)`与`商务部分 团队配置(4分)`在 requirements 中各自独立成行，`scoring_volume` 分别为 technical/business。
3. 闭环：评分标准含「须提供承诺函，否则不得分」→ `remarks_constraints[commitment_letter].zero_score_if_missing=True` → `form_requirements` 注册（`origin="scoring_remark"`）→ `build_digest` 后 `linked_scoring_ids=["S-01"]` 回填。
4. 形式模板端到端：合成格式区含《技术要求应答表》与无意义表名《附件五》，均按列拓扑判 `deviation_table`；`fill_rules.scope_mode` 正确区分 `all`/`deviations_only`；信函提取 salutation/≥2 条 body_mandates/特此承诺/签署块；格式区外须知提取 `signature_seal`（每页盖章+骑缝章+正副本份数）与 `electronic_file`（U盘+PDF/Word+纸质一致）。
5. 幂等：同一文件重复 `merge_form_requirements`，`added=0`、总数不变。
6. 格式区隔离：`mask_format_zones` 屏蔽口径不变，样表值（服务器配置要求）不进技术矩阵，形式提取单独分流。

## 五、覆盖范围与局限（如实声明）

1. **未覆盖真实 RAGFlow / 内网 Qwen / 生产 MySQL**：LLM 精修以本地模型替身（`is_real_model` 协议桩）验证调用次数（单次批量）、合法枚举收敛与异常显式落审计；真机端到端指标留 `.17` 三行业终验（§7.4），本卡不做任何公网/内网真实调用。
2. **挂载层承诺函关键词误判（既存问题，非本卡引入）**：`technical_clause_cleaning` 将评分标准提及「承诺函」的评分行标 `non_technical(commitment)`，`is_mount_candidate` 随之拦截技术挂载。本卡已在 digest 层修复 S 编号丢失（结构证据优先）；挂载层两个文件不在任何 Wave 1 智能体独占清单内，未改动，建议 Wave 2 立项裁决。
3. **D 族序号空格变体**：`1. `（点后空格）按常见排版支持；`1.5倍` 等小数形态由后置非数字守卫拦截，不误拆。
4. **审计别名**：`skipped_business` 作为 `non_technical_rows` 的兼容别名同值输出，旧审计消费者口径不变；计数含义为「识别为商务/价格的评分行」，行本身不再丢弃。
5. 本地门禁合计实跑约 2 分钟（pytest 定向 2s + 抽查批约 2.5min + 公共门禁约 40s），满足 < 3~5 分钟目标；全量 1000+ 用例回归交 GitHub CI。

## 六、封板轮验证（2026-12-22，PR #83 审查闭环 · 实跑全绿）

PM 拍板采用选项 1：授权在本分支最小化更新 `tests/backend/test_iss076_review_closeout.py`（5 例旧断言）与 `backend/bid-core/icg/domain/parse_postprocess.py`（仅评分行后处理分组纳入 `scoring_volume`），一次性清零 CI 5 例断言与本轮 Devin Review 7 个真实缺陷。本轮全部修复、回归测试与门禁实跑结果如下。

### 1. 八项修复与回归证据（逐项对应，全部实跑通过）

| # | 缺陷 | 修复落点 | 回归测试 | 实跑结果 |
|---|---|---|---|---|
| 1 | CI 5 例断言编码「商务行解析即丢」旧语义 | `test_iss076_review_closeout.py` 5 例升级为 volume 语义（行保留 + `volume` 归属断言 + 离开分区恢复推断断言） | 同文件 79 例 | **79 passed / 0 failed**（1.40s） |
| 2 | `plan_merges` 评分行分组未纳入 `scoring_volume`，双卷同名同分行合并拒收 | `parse_postprocess.py` 候选对循环分卷拦截（双方均带卷且不同即跳过合并与建议） | `test_after_extraction_never_rejects_cross_volume_same_name_rows`（集成：提取 + `after_extraction`，技术/商务各一条 4 分团队配置 → 两条均有效互不拒收）；`test_after_extraction_still_merges_same_volume_duplicates`（同卷去重语义不破坏） | 通过 |
| 3 | 评分计数不分技术/全量：商务评分表存在即跳过技术兜底、掩盖缺失门禁 | `tender_orchestrator.py` 兜底跳过判定只看 `volume=="technical"` 表行（模型 scoring 提示词本就只收技术评分）；`technical_clause_extract.py` 文件审计新增 `technical_scoring_rows`，`refresh_scoring_extract_gate` 聚合与缺失判定全部改用技术计数（存量审计回退全量，彼时商务行未入库口径等价） | `test_business_scoring_table_does_not_mask_technical_missing_gate`（有商务表零技术行 → 门禁仍触发 + 商务行保留在库）；`test_technical_scoring_rows_relax_missing_gate` | 通过 |
| 4 | 形式库单表平铺：文件替代后旧模板残留、新版规则无法覆盖 | `form_template_extract.py` 新增 `form_requirement_files` 逐文件桶 + `store_file_form_items`（重解析整桶替换）+ `add_file_form_items`（源 C 并入）+ `rebuild_form_requirements`（仅未废止有效文件重建活跃库，按 `tender_files.order` 倒序合并，新版/补遗显式规则优先）；`refresh_scoring_extract_gate` 同一刷新时机挂钩重建，异常显式落 `form_extract_audit.rebuild_error` 不静默；`merge_form_requirements` 收编为按 file_id 路由的兼容包装 | `test_per_file_store_rebuilds_active_library_on_supersession`（旧版 deviations_only + 独有模板 → 新版替代后活跃库仅剩共享模板且 `scope_mode=="all"`）；`test_reparse_replaces_file_bucket` | 通过 |
| 5 | 评分表备注列无显式映射：内容丢失或并入 criteria 污染分值 | `scoring_table.py` 新增 `REMARK_HEADS`/`remark` 列角色；`_row_from_cells` 备注只读本行显式格（不进跨行继承缓存），独立落 `ScoringRow.remarks` 传入五件套提取；`build_scoring_five_pack` 提取语料并入备注原文 | `test_remarks_column_extracted_and_bridged_to_form_requirements`（备注列在分值列前：约束提取 + 空白不继承 + 分值不污染 + 集成注册 form_requirements）；`test_remarks_column_after_score_column_never_pollutes_score`（备注列在分值列后变体） | 通过 |
| 6 | 同类型不同报告共享身份键被合并为一 | `extract_formal_deliverables` 身份纳入归一化限定语主题（`_deliverable_subject` 剥句首主语/动作词，性能/可靠性各自独立；同主题不同措辞 template_id 相同自然去重） | `test_distinct_report_subjects_stay_separate_same_report_dedupes`（性能+可靠性两条均保留；性能两处提及去重为 1 条） | 通过 |
| 7 | 格式块多信函扫描遇授权书即 break 终止 | 遍历全部文本候选不再提前 break；授权书仅 `continue` 跳过（排除词族补「法定代表人授权/授权书」）；整块回退按信函身份键去重不重复合并 | `test_multi_letter_scan_skips_delegation_and_registers_commitment`（空行分隔的授权书+交付承诺函 → 授权书跳过、交付承诺函准确登记） | 通过 |
| 8 | `_row_from_cells` 首次 annotate 前未绑 `part_context`，商务分区下公式行被粘成 price | `_row_from_cells` 新增 `part_context` 参数，行构造时先落 `part_name` 再 annotate，分区锁定先于公式语义生效 | `test_business_part_price_formula_item_stays_business`（商务部分「价格评估」→ `volume=="business"`） | 通过 |

### 2. 本地极速门禁（封板轮实跑，全部 exit 0 / 0 failed）

| 命令 | 结果 |
|---|---|
| `python -m pytest -q tests/backend/test_iss084_scoring_five_pack.py tests/backend/test_iss084_form_template_extract.py tests/backend/test_iss076_review_closeout.py tests/backend/test_iss083_scoring_volume.py tests/backend/test_iss076_identity_scoring.py` | **194 passed / 0 failed**（3.80s；含新增回归 11 例） |
| `python backend/bid-core/export_openapi.py --check` | exit 0，零漂移（未改 schema） |
| `node scripts/check-project-governance.cjs` | exit 0（治理检查通过） |
| `node --test tests/governance/*.test.cjs` | exit 0 |
| `git diff --check` | exit 0 |

### 3. 广域影响面抽查（封板轮实跑，0 真实回归）

| 套件批 | 结果 |
|---|---|
| 解析/后处理批 14 套件（test_parse_postprocess/decisions/jobs/omissions/review/quality、iss068/069/078/079/080/083parse_guard、merge_checklist、history_bid_parse_acceptance） | **139 passed / 0 failed**（4 skipped，204s）——`parse_postprocess` 为共享基础设施，重点抽查合并/补遗/冲突语义无回归 |
| 技术卷/编排批 9 套件（technical_digest/only/coverage_view/response_plan/constraint_check/quality、parse_model_lock、parse_model_resolution_error、iss067_mysql_touch_merge） | **93 passed / 0 failed**（3 skipped，56s） |

### 4. 上一轮遗留项的封板处置结论

1. 第三节第 1 类「设计内语义更替」5 例：**已在本轮按 PM 授权升级断言**（修复 1），`test_iss076_review_closeout.py` 79/79 全绿，CI 红叉根因消除。
2. 第三节第 2 类「并行工作区交叉污染」（`test_unbounded_sla_intervals`/`test_certification_holder`/`t32` 瞬态）：封板轮改在独立 `git worktree`（`b4d52d4` 干净检出）执行，与并行会话文件写入完全隔离；本轮全部抽查零瞬态失败，证实上一轮失败确属共享工作区污染而非本卡回归。
3. 第五节第 2 项挂载层承诺函关键词误判仍为既存问题（非本卡引入、文件不在授权清单），留 Wave 2 裁决，本轮未改动。
