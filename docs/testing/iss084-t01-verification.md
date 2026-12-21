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

这些测试的语义意图（商务行不进技术卷）在新行为下依然成立——由 `technical_scope.scoring_volume_allows_mount`/`is_mount_candidate` 拦截技术挂载（本卡新测试 `test_mount_interception_blocks_business_rows` 已锁定），只是表示层从「行不存在」变为「行存在且 volume 正确」。**处置**：该文件不在本卡文件互斥清单（只允许改动独占文件）内，未改动；建议登记后续微任务把断言升级为 volume 语义（如 `all(row.volume == "business" for row in rows)`）并纳入 PR-4/PR-5 收口。CI 全量回归在红绿上受此影响，已在本记录与交付文档显式声明，不隐瞒。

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
