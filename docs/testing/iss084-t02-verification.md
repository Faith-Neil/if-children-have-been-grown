为什么有这个文件：记录 BE-ISS084-T02（PR-2 评分镜像大纲 + 蓝图体裁/篇幅预算 + L2 分体裁目视锚定 Prompt）的真实验证命令、结果、覆盖范围与局限。

它解决什么问题：避免把本地通过写成真实服务已实现；如实区分「本卡验证结论」「跨卡集成缺口」与「真机终验留白」。

# BE-ISS084-T02 验证记录

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务 | [BE-ISS084-T02](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t02) |
| 状态 | in-review |
| 日期 | 2026-12-22 |
| 分支/基线 | `feat/iss-084-pr2-mirror-outline-and-genre-prompt` @ `origin/main f12126a`（PR #81 合入后） |

## 一、§7.3 PR-2 定向门禁（实跑，全部通过）

| 命令 | 结果 |
|---|---|
| `python -m pytest -q tests/backend/test_iss084_scoring_mirror_outline.py tests/backend/test_iss084_genre_prompt_and_budget.py tests/backend/test_iss068_volume_blueprint_prompt.py tests/backend/test_iss083_section_boundary.py` | **210 passed / 0 failed**（88.61s） |
| `python backend/bid-core/export_openapi.py --check` | exit 0：`[OK] OpenAPI contract (demo-v1.json) is 100% consistent`（零漂移，PR-0 契约冻结生效，本卡未改 schema） |
| `node scripts/check-project-governance.cjs` | exit 0：`治理检查通过：1107 份 Markdown、582 项任务、84 项 Issue` |
| `node --test tests/governance/*.test.cjs` | exit 0 |
| `git diff --check`（本卡全部改动文件） | exit 0，无空白错误；3 个新增未跟踪文件（镜像模块 + 2 测试）经 grep 逐行核查无行尾空白 |

新增测试构成：`test_iss084_scoring_mirror_outline.py` 9 例（模式选择与回退/镜像保序与体裁挂载/叶子不变量/replace 继承/workspace 暴露/find_samples 薄封装/sub_id 命名空间化/执行叶/单行拆子项/零信号独立章）；`test_iss084_genre_prompt_and_budget.py` 6 例（蓝图体裁字段与预算/section_profile 阈值/目视锚点 P1/承诺函 System 切换/偏离表延迟装配/ImportError 回退）。

## 二、关键行为抽查证据（实跑截取）

1. **模式选择**：2+ 技术叙述评分项 → `scoring_mirror`；仅 1 项且无子项/最低价法信号 → `topic` + 「本项目无细分技术评分表（最低价法或单一综合项），已自动回退主题目录模式」；人工 `topic` 偏好优先并记录「人工选择主题目录模式」；单一综合项带 ≥2 显式子项仍走镜像（§4.1 例外口径）。
2. **镜像保序**：3 个评分项（实施组织 20 分/服务方案 30 分/应急保障 10 分，乱序输入）按评分表原顺序成 L1 章；`sub_items` 按原序成 L2 叶；`scoring_item_id`/`score_weight`/`required_phrases`/`grading_rubric` 落 headings 与 tasks 双侧。
3. **叶子不变量**：全部任务挂在叶子节，父章零直挂（`enforce_leaf_mounts` 通过）；无子项评分项得结构化执行叶而非要点拆分。
4. **体裁挂载**：承诺函（target=technical，linked 评分项）插入对应章末尾且 `rendering_genre/commitment_letter` + `form_template_id` 落节点；偏离表（inline_section）按 format_order 卷首/卷末；business/packaging 文书零入技术目录、进 `form_compliance_checklist` 且幂等。
5. **replace 继承**：旧前端形态 payload（仅 level/title/task_id）保存后七键元数据零丢失；显式传入新值优先；已生成正文节体按 task_id 迁移保留。
6. **篇幅预算**：`total_words=20000` 时 usable=17000（15% 余量）；高分值叶 target 显著高于低分叶且全部 clamp 在 [800,3200] 步进 50；承诺函固定 400/650/900、偏离表 0/0/0；审计 capacity_source/total/usable 落 `document_blueprint["budget"]`。
7. **目视锚点块**：`build_section_prompt` 输出含「必备露出要素」与「严禁深埋」位置硬约束；裁剪到最激进 DROP_STAGES 时 P1 块仍完整保留。
8. **承诺函链路**：`section_system_for_genre(genre="commitment_letter")` 输出四段结构与 T2/T3 禁令；`produce_section` 合成主行走通检索/Prompt 链路不误报未挂接；模板约束块含称呼/承诺事项/特此承诺/签章要素。
9. **偏离表延迟装配**：genre=deviation_table 叶子零检索调用、零自由写作，审计 `skipped: deviation_deferred`；`render_deferred_deviation_sections` 在叙述正文完成后装配；模拟 `deviation_renderer` 不存在（ImportError）时自动回退 legacy markdown_table 路径，主流程零阻塞。

## 三、受影响回归说明（实跑，本卡 0 真实回归）

- 定向套件内含 `test_iss068_volume_blueprint_prompt.py` 与 `test_iss083_section_boundary.py` 两个存量套件，与新增 15 例合计 210 例全绿——蓝图/Prompt/节边界既有行为零回归。
- `test_iss076_review_closeout.py` 5 例失败为 T01 设计内语义更替（商务评分行从「解析即丢」改为「保留带 volume」，定稿 §3.2 明确推翻旧断言），与本卡改动零交集；该文件不在本卡互斥清单，未改动。逐例归因见 `iss084-t01-verification.md`。
- 并行工作区交叉污染：本工作区含其他智能体在途修改（`technical_verifier.py`/`evidence_gate.py`/`export_*`/`deviation_renderer.py` 等），本卡 PR 只含独占文件，CI 干净合并树不受其影响。

## 四、跨卡集成缺口（重要，如实声明）

### 现象

`tender_orchestrator.py`（**T01 独占文件，本卡红线禁改**）有两条路径调用 `plan_technical_outline`：

1. `apply_technical_outline`（解析事务内，行 489-494）：传完整 workflow，`form_requirements` 已在同事务内先于大纲合并——**镜像树体裁节挂载完整，`outline_mode` 正常落盘，功能完整**。
2. `_refresh_technical_outline_unlocked`（锁外模型重跑，行 581-620；服务于解析后模型精修与 `rebuild_technical_outline_model` 人工重建）：草稿拷贝仅含 `requirements`/`files`/`technical_sidecars`/`response_tasks`/`technical_facts`/`technical_promises`/`tree_model` 七键，**缺 `form_requirements`/`outline_mode_preference`**；写回时 `technical_outline` 字面量（行 685-695）**未含 `outline_mode`/`outline_mode_reason`**。

### 后果

- 配置了可用本地模型的环境（生产 `.17` 主路径）：解析事务内已生成含体裁节的完整镜像目录，随后被锁外刷新路径的不含体裁节版本**覆盖**（体裁节丢失、模式元数据丢失、`form_compliance_checklist` 事务内版本幸存但不再更新）。
- 无可用本地模型的环境（CI/纯本地开发）：刷新路径不执行，事务内版本即终态，**功能完整**。
- `outline_mode_preference` 缺失影响人工模式偏好在重跑时的延续。

### 为何不修

文件互斥红线（定稿 §6.3 + 任务卡）将 `tender_orchestrator.py` 划归 T01 独占；本卡任何修改即违线。在本卡独占文件内无法完整修复——偏离表模板只存在于 `form_requirements`（格式区提取结果），草稿不含即无从重建； scoring 备注桥接子集可部分重建承诺函但无法覆盖偏离表，半成品 shim 反而制造行为不一致，故不采用。

### 修复配方（建议 T01 修订 PR-1 或 Wave 2/PR-5 合龙实施，约 4 行）

1. `_refresh_technical_outline_unlocked` 草稿拷贝增加：`"form_requirements": list(workflow.get("form_requirements") or [])` 与 `"outline_mode_preference": workflow.get("outline_mode_preference")`；
2. `write_outline` 写回字面量（或 actual 根级）增加：`"outline_mode": draft.get("outline_mode") or "topic"` 与 `"outline_mode_reason": draft.get("outline_mode_reason") or ""`；
3. 回归验证：合龙后在配模型环境重跑解析，核查 `technical_outline.headings` 含 `rendering_genre` 节点且 `outline_mode == "scoring_mirror"`。

## 五、覆盖范围与局限（如实声明）

1. **未覆盖真实 RAGFlow / 内网 Qwen / 生产 MySQL**：模型归类以替身桩（usable_local_model 协议）验证调用形状与异常审计；真机指标 3（镜像结构对齐度 100%）与指标 4（评委 3 秒目视可达率 ≥92%）留 `.17` 三行业终验（§7.4），本卡不做任何公网/内网真实调用。
2. **PR-3 未合入时**：偏离表节与内嵌偏离表走既有 `markdown_table` 回退路径（列路由为旧启发式）；合入后零改动自动接管 `render_deviation_section_markdown` 确定性装配。两条路径均有测试锁定。
3. **页数上限识别**：仅覆盖「技术标/技术分册…不超过/不得超过/控制在 N 页」双向语序通用句型；其他表述形式不识别时按基准容量兜底（宁可宽松不可误伤）。
4. **`generation_orchestrator.py` 零改动说明**：`document_blueprint`（含 budget 审计）已在 `VOLUME_DRAFT_KEYS` 持久化白名单，蓝图随草稿天然落盘，无需新增键。
5. 本地门禁合计实跑约 2.5 分钟（pytest 定向 89s + 公共门禁约 40s），满足 < 5 分钟目标；全量 1000+ 用例回归交 GitHub CI。

## 六、Devin Review 封板修复轮（PR #84 终审清零，实跑证据）

### 修复清单（5 项全部落地，全部有回归测试锁定）

| 级别 | 位置 | 缺陷 | 修复 |
|---|---|---|---|
| P0 | `scoring_mirror_outline.py` `normalize_scoring_title` | 无分隔符业务数字词（`三级故障响应方案`/`7×24小时响应服务`）被误剥离首部，破坏标题语义 | 仅剥离完整序数标记（`第三章`/`第1部分`）或带明确分隔符的枚举前缀（`三、`/`3.`/`(3)`/`（三）`）；无分隔符数字词原样保留 |
| P0 | `technical_volume.py` `_inline_table_already_rendered` | 正文任意位置命中表头前两列通用名（`序号`+`招标要求`）即误判偏离表「已渲染」而跳过必交表追加 | 优先在偏离表标题节内核验完整解析表头；无标题节时核验全文是否存在含全部列的完整同构表头行；缺列/无标题节均照常追加 |
| P0 | `scoring_mirror_outline.py` `select_outline_mode` | `技术部分：70%/价格部分：30%` 百分比总述启发式压盖已成功解析的多条技术评分明细行，误回退 topic | 百分比总述仅在未解析出有效技术明细行时才构成回退信号；明确勾选标注的最低价法/单一来源否决权完整保留 |
| P1 | `technical_blueprint.py` `assign_word_budgets` | 页数硬上限过紧时 800 字单节保底合计静默突破招标容量 | 目标总和超出可用容量时按比例压缩至容量内（保底让位硬约束），审计落 `budget.budget_constrained`+`compression{before,after,capacity}`；数学上不可行时显式 `budget_conflict`，绝不静默超发 |
| P1 | `scoring_mirror_outline.py` `_model_tech_mounts`（经 `technical_digest_outline._stage_mount`/`_select_merged_mounts`） | 镜像增量挂载仅剩 1~2 条待挂条款时，任何分配必然 100% 触发 50% 集中度上限，连拒 3 次无谓回退 | 镜像增量场景按离散可行上限 `max(1, ceil(total×cap))` 判定（仅剩 1 条时 1 条合法）；`topic` 模式全量挂载维持原比例上限不变（调用点默认 False） |

### 新增回归测试（5 例，本轮实跑全绿）

1. `test_normalize_scoring_title_strips_only_delimited_enumeration_prefixes`——9 组断言：`三、三级故障响应方案`→`三级故障响应方案`；`三级故障响应方案`/`7×24小时响应服务`/`3.5倍性能保障` 原样保留。
2. `test_percentage_summary_does_not_veto_detailed_scoring_rows`——分行百分比总述 + 两条裸数字分值技术评分行仍启用 `scoring_mirror`；`最低评标价法（√）` 显式勾选仍否决定回退 topic（否决权保留对照）。
3. `test_unrelated_table_with_shared_generic_columns_does_not_suppress_mandatory_deviation_table`——响应节含 `序号|招标要求|落实措施` 无关表格时导出仍保留完整偏离表；同构完整表格在偏离表标题节内时不重复追加（正对照）；标题节内表头缺列时仍追加（缺列对照）。
4. `test_budget_compression_stays_within_tight_page_cap`——10 页硬上限（usable=5950）配 10 个叙述节：总目标 ≤5950、逐节为正、`budget_constrained=True`、`compression{before:8000, after≤5950, capacity:5950}`。
5. `test_single_remaining_clause_model_mount_accepted_without_fallback`——3 评分章各 1 叶、仅剩 1 条巡检条款模型挂载：首次合法分配即通过（模型恰好调用 1 次）、零 `scoring_mirror_mount_fallback` 回退审计、条款落模型指定叶。

### 本轮门禁实跑结果（全部通过）

| 命令 | 结果 |
|---|---|
| 定向四套件（同第一节命令） | **52 passed / 0 failed**（1.85s，干净 PR-2 提交树） |
| 受影响回归抽查（`test_ai_outline_auto_tree_build`/`auto_remediation`/`score_weight`/`generation_expand`/`batch_pipeline` + `test_evidence_mount`/`evidence_mount_contract` + `test_iss076_clause_mount`） | **77 passed / 0 failed**（31.14s）——`_stage_mount`/`_select_merged_mounts` 签名扩展对 topic 主路径零回归 |
| `python backend/bid-core/export_openapi.py --check` | exit 0，100% consistent 零漂移 |
| `node scripts/check-project-governance.cjs` | exit 0（1096 份 Markdown / 582 任务 / 84 Issue） |
| `node --test tests/governance/*.test.cjs` | exit 0 |
| `git diff --check` | exit 0，无空白错误 |

### 关于定向套件例数的如实修正

第一节记录的「210 passed」取自并行共享工作区——当时该工作树混有其他智能体**未提交**的存量套件扩张（`test_iss068`/`test_iss083` 在途版本），非 PR-2 分支真实内容。本轮在干净隔离 worktree（`if-children-pr2-wt`，纯 PR-2 提交树）复跑：存量两套件在 `origin/main` 与 PR-2 分支均为 19+13=32 例，加本卡 20 例合计 **52 例**，全部通过、0 failed。无论何种树态，本卡文件行为零失败结论一致；全量 1000+ 用例回归仍以 GitHub CI 干净合并树为准。

### 封板轮工作区说明

本轮修复在隔离 worktree 完成，因共享工作区被并行智能体频繁切换分支（PR-1/PR-3/PR-4 交替），存在写串分支风险；PR-2 分支基线 `5c8c616` 在本地与远端始终完好，本轮在其上单独追加一笔封板提交。
