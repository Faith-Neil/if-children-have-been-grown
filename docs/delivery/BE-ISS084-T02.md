为什么有这个文件：记录 BE-ISS084-T02（PR-2 评分镜像大纲 + 蓝图体裁/篇幅预算 + L2 分体裁目视锚定 Prompt）的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：主题式模型骨架与评标办法顺序脱节、评委扫读找不到得分点、字数分配无依据、承诺函与技术叙述混写越权、旧前端保存洗空体裁元数据。

# BE-ISS084-T02 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-T02 |
| 代码解释 | [BE-ISS084-T02](../code/BE-ISS084-T02.md) |
| 验收 | 定稿 §4.1/§4.2/§4.3 落地；新增 2 套 15 例合成测试全绿；§7.3 PR-2 定向门禁 210 例全绿；OpenAPI 零漂移、治理检查、治理测试、`git diff --check` 实跑通过；T01 独占文件刷新路径存在跨卡集成缺口已如实记录并给出修复配方，详见[验证记录](../testing/iss084-t02-verification.md) |
| 项目进度 | PR-2 本地实现与验证完成，最高 in-review；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T02 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务卡 | [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t02) |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |
| 实际修改 | `domain/scoring_mirror_outline.py`（新增，镜像树生成）、`domain/technical_digest_outline.py`（模式选择接入 + 元数据传播 + 体裁节校验豁免）、`domain/technical_outline.py`（outline_mode 落盘 + replace_outline 元数据继承）、`domain/outline_orchestrator.py`（plan 端点接收 outline_mode 偏好）、`domain/technical_blueprint.py`（体裁调度 + 篇幅预算公式）、`domain/technical_section_prompt.py`（分体裁 System + 目视锚点 P1 块）、`domain/technical_volume.py`（find_samples 薄封装 + 偏离表延迟装配软解耦 + 分体裁生成接线） |
| 验收证据 | 见[验证记录](../testing/iss084-t02-verification.md) |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |

## 关联与状态

- 日期：2026-12-22；里程碑：ISSUE-084 Wave 1 PR-2；分支 `feat/iss-084-pr2-mirror-outline-and-genre-prompt`，基线 `origin/main @ f12126a`（PR #81 合入后）
- 本地验收状态：通过；合入/发布状态：未合入、未发布
- 文件互斥遵守：未触碰 `workflow_schemas.py`/`demo-v1.json`/`types.ts`/`DOCUMENT_INDEX.md`/`TASK_BOARD.md`/`PROJECT_STATUS.md`/`issues/*`/`workflow_orchestrator.py`/`frozen_error_codes.py`/`infra/ragflow_client.py`/`tender_orchestrator.py`（T01 独占）；`generation_orchestrator.py` 在允许清单但无需改动（`document_blueprint` 已在 `VOLUME_DRAFT_KEYS` 白名单内，蓝图随草稿天然落盘）；未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`

## 完成内容

### 1. 评分镜像大纲与优雅回退（§4.1，新增 `domain/scoring_mirror_outline.py`，575 行）

1. `select_outline_mode`：默认 `scoring_mirror`；`len(tech_scoring) >= 2`（或单一综合项但显式 `sub_items >= 2`）且非 `non_detailed_scoring_method` 时启用镜像；否则自动回退 `topic` 并写入用户可读原因「本项目无细分技术评分表（最低价法或单一综合项），已自动回退主题目录模式」；人工 `requested_mode == "topic"` 时尊重人工选择并记录「人工选择主题目录模式」。
2. `build_scoring_mirror_tree`：一级章/二级小节严格按评分表原顺序镜像，`normalize_scoring_title` 只剥离分值括号与序号前缀、保留评委熟悉的评分项原词（不再触发主题模式 `_title_copies_point` 误杀）；`sub_items >= 2` 时逐子项映射 L2 叶，子项与得分要点数量一致且无显式映射时按原顺序一一对应（T01 拆分保序契约）；无子项时创建结构化执行叶，全量遵守 `enforce_leaf_mounts` 叶子挂载不变量（父章不直接挂任务）。
3. 非评分技术条款归位：`cross_references` 明示 T-xx 直挂对应镜像叶；与全部评分叶零词面信号的独立条款预置收束——背景/资产范围类 ≥2 条前置「项目理解与总体实施方案」章，其余后置「技术保障与合规响应」章，有任何相似信号的条款仍交模型/自动挂载（避免脆弱词表误拆语义相关条款）；剩余 T-xx 模型可用时仅调原阶段二 `MOUNT_SYSTEM` 归类（骨架零幻觉、耗时减半），无模型走 `auto_mount_remaining` 确定性兜底，模型失败显式落 `scoring_mirror_mount_fallback` 审计绝不吞错。
4. 形式体裁节挂载：`commitment_letter`（target_volume ∈ technical/both）按 `linked_scoring_ids`/`_linked_scoring_keys`（兼容 S 编号与评分项原词两种桥接形态）追加到绑定评分章末尾，未绑定的收束书末独立节；`deviation_table`（technical + inline_section）按 `format_order` 前置卷首或后置卷末；business/packaging 文书一律不进技术目录，记入 `workflow["form_compliance_checklist"]`（幂等去重，含不入卷原因）。
5. 单评分行拆多子项但只有一条评分证据时，子项叶按「评分表直接支撑」处理：镜像骨架叶不被既有「空任务」校验误报，`unmounted_digest_refs` 重算剔除已挂镜像叶的编号，校验快照与目录事实一致。
6. 元数据七键（`rendering_genre`/`form_template_id`/`scoring_item_id`/`score_weight`/`word_budget`/`required_phrases`/`grading_rubric`）向 headings 与 tasks 双向传播；体裁节 word_budget 预置（承诺函 400/650/900，偏离表 0/0/0 不占模型预算）。
7. 镜像骨架不要求模型可用：`plan_technical_outline` 镜像路径返回前清 `_outline_model_error`、置 `outline_source="scoring_mirror"`、`tree_model_failed=False`；无模型时确定性自动挂载仍保证目录先进入人工确认闸门。

### 2. `replace_outline` 元数据继承保护（§7.2 风险 1）

- 按 `task_id`（优先）或标题从上一版目录继承未显式传入的七键元数据，显式传入的非空值永远优先；旧前端（只传 level/title/requirement_id/task_id）保存目录零丢失。
- 正文保留链路不受影响：按 task_id/标题用 `section_body_for` 提取旧节体迁移，删节条款退回未挂载池打 `pool_origin=user_removed` 不变。
- `outline_mode`/`outline_mode_reason` 在 replace 后从上一版目录继承，人工重排不洗模式事实。
- `validate_plan` 的校验任务集排除纯体裁节（无挂载要求的 commitment_letter/deviation_table 不误报空任务），重排后校验快照重算保持一致。

### 3. 蓝图体裁调度与 15% 余量篇幅预算（§4.2，`domain/technical_blueprint.py` +243 行）

1. `build_document_blueprint` 每节输出 `rendering_genre`、`form_template_id`、`form_requirement`（模板要素载荷：称呼/承诺事项/结语/签章栏/签章规则/scope_mode）、`scoring_item_id`、`required_phrases`、`grading_rubric`、`score_weight`、`word_budget`。
2. 篇幅预算公式：`RESERVE_RATIO = 0.15` 版式结构余量；`W_usable = W_cap × 0.85`；容量读取顺序为显式字数/页数参数 → workflow 结构化容量字段 → 招标原文「技术标…不超过 N 页」通用句型（`CHARS_PER_PAGE = 700` 换算，只命中明确技术卷语境，不误读 PDF 解析限制）→ 按叶子规模基准容量兜底。
3. 非叙述节先行锁定：commitment_letter 固定 400/650/900；deviation_table 0/0/0 不占模型生成预算。
4. 叙述节按「65% 分值权重 + 35% 平方根条款密度」合成权重分配：`target = clamp(round(W_remaining × w_i / 50) × 50, 800, 3200)`，`min = target × 0.8`，`max = target × 1.15`；无分值前导/保障节保底权重 `0.35/N`；分配审计（reserve_ratio/capacity_source/total/usable/narrative/commitment）挂 `document_blueprint["budget"]` 随草稿落盘可查。
5. `_section_profile` 联动（`technical_volume.py`）：`target >= 2200` 用 `SECTION_CORE_CALL`（4096 tokens），`1300 <= target < 2200` 用 `SECTION_NORMAL_CALL`（2048），`< 1300` 或体裁节用 `SECTION_BRIEF_CALL`（1200）。
6. `outline_theme_collisions` 豁免：同一主题命中 ≥2 个不同评分镜像章（distinct scoring_item_id）时不再误报「主题重复」——镜像主干按评分表原顺序排节是设计语义而非主题堆叠。

### 4. L2 分体裁 Prompt 与评委目视锚定（§4.3，`domain/technical_section_prompt.py` +148 行）

1. narrative/structured_table 节新增 P1 不可裁块 `【评分目视锚点】`（`BLOCK_PRIORITY = 1`、`PROMPT_BLOCK_CAPS = 450`、DROP_STAGES 永不丢弃）：列出必备露出要素（≤6 条）与位置硬约束——编号子标题 / 首段前 120 字加粗核心句 / 节首顶置摘要表首列三选一，严禁深埋；`grading_rubric` 经 `_rubric_action_guidance` 压缩为高分档可执行指令（excellent/tiers 首档/扣分触发项/零分红线，缺结构化细则时给通用但不编造的指引）。
2. `COMMITMENT_LETTER_SYSTEM` 专用信函 System：四段结构（顶格致送称呼未知写 `[待人工补充：采购人名称]` → 承诺导语 → 编号分条承诺 → 独立行 `特此承诺。` → 签章栏日期留空槽）；严守 ISSUE-083 分级——T2 未拍板写 `[待商务确认：具体增值项]`，严禁「不可撤销/无条件/无限连带赔偿/放弃抗辩」等 T3 越权措辞；严禁 SOP 流程图与架构表。
3. `section_system_for_genre` 按体裁切换 System；`produce_section` 接线——承诺函节构造合成主行，让检索、Prompt、Evidence Gate 与失败审计链路照常运行，绝不误报「未挂接」。
4. P1 块 `【承诺函模板约束】`（caps 450、永不丢弃）：模板称呼/必答承诺事项（≤8 条）/结语固定用语/签章栏要素/签章规则注入，缺失信息只写占位符严禁编造签署人。
5. 承诺函节不写编号子标题规则（信函体裁无 X.1 子节），表达约束切换为信函专用表述。

### 5. 偏离表确定性装配软接线（`domain/technical_volume.py`）

1. `find_samples` 收口为兼容薄封装：优先读 `workflow["form_requirements"]` 中 `genre == "deviation_table"` 记录并转换渲染契约（列语义角色、fill_rules scope_mode → all/deviations/unspecified）；仅历史项目无形式库时回退旧扫描。
2. `render_deferred_deviation_sections`：`deviation_table` 叶子节跳过检索与自由写作（`skipped: deviation_deferred` 审计），在全部叙述节与承诺函正文完成后确定性装配——`try/except ImportError` 软解耦：PR-3 `deviation_renderer` 已合入走 `render_deviation_section_markdown`，未合入自动回退既有 `markdown_table` 路径，两 PR 任意合入顺序互不阻塞；渲染异常显式落 `deviation_render_error` 审计不吞错。
3. `export_parts` 内嵌偏离表同样软接线，`_inline_table_already_rendered` 防止正文已含节内偏离表时文末重复拼接。
4. `build_volume_blueprints` 把 `rendering_genre`/`word_budget` 传入节蓝图条目，供 `_draft_one` 联动 `_section_profile` 与 `section_system_for_genre`。

### 6. 模式偏好入口（`outline_orchestrator.py` +2 行）

- `plan` 端点接收 `payload.outline_mode` 写入 `workflow["outline_mode_preference"]`，供 PR-5 前端 Segmented 切换透传；`select_outline_mode` 同时兼容 `requested_outline_mode` 键。

## 影响面核查（PRD/ROADMAP/ARCHITECTURE/Issue 对齐）

- OpenAPI 契约零新增零漂移：PR-0 已冻结 `outline_mode`/`rendering_genre` 等可选字段，本卡只生产数据，不改 schema；`export_openapi.py --check` 实跑一致。
- 前端无改动：PR-5 范围；后端 `replace_outline` 继承保护保证 Wave 1 期间旧前端保存零丢失（§7.2 风险 1 后端兜底已落地）。
- 无数据库迁移：`outline_mode`/体裁元数据均为 workflow JSON 读时补默认字段；存量已确认项目读时推断 `outline_mode="topic"`（workspace_fields 与 replace_outline 缺省即 topic），绝不强行重排覆盖用户已确认旧目录（任务卡禁令遵守）。
- 安全红线：全流程无公网调用；镜像骨架确定性零模型依赖；无真实客户专名、无样本硬编码、零行业分支（执行叶标题取评分项语境通用语义「实施安排」，独立章标题无行业词）。

## 已知局限与后续

1. **跨卡集成缺口（重要，已在验证记录详述）**：`tender_orchestrator.py` 属 T01 独占、本卡红线禁改。其 `_refresh_technical_outline_unlocked`（锁外模型重跑目录路径）草稿拷贝缺 `form_requirements`/`outline_mode_preference` 键，且写回时未把 `outline_mode`/`outline_mode_reason` 纳入 `technical_outline` 字典。后果：配置了可用本地模型的环境（生产 `.17` 主路径）中，解析事务内已正确生成含体裁节的镜像目录，会被锁外刷新路径的不含体裁节版本覆盖。无模型环境（CI/本地开发）不受影响；修复配方（草稿拷贝加键 + 写回加键，约 4 行）已写入验证记录，建议 T01 修订 PR-1 或 Wave 2/PR-5 合龙时实施。
2. **`test_iss076_review_closeout.py` 5 例设计内语义更替**：与 T01 同源（商务评分行保留语义），该文件不在本卡互斥清单，未改动；逐例归因见 T01 验证记录，结论一致。
3. 真实 RAGFlow/内网 Qwen/MySQL 未覆盖：模型归类以替身桩验证协议正确性，真机指标 3/4（镜像对齐度/目视可达率）留 `.17` 三行业终验（§7.4）。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无直接影响：本卡为 ISSUE-084 技术分册质量工程内部实现，PRD 主流程（解析→目录确认→分节生成→导出）不变，仅目录质量与体裁合规性提升 |
| ROADMAP | 无影响：ISSUE-084 已在路线图登记，本卡为其 Wave 1 子任务不新增里程碑 |
| ARCHITECTURE | 无影响：新增模块在既有 `icg/domain` 分包边界内，无新服务、无新端点 |
| Issue 看板/详情 | 本卡红线禁改 `issues/*`；由主 Agent/PM 在 PR 合入后统一收口状态 |
| TASK_BOARD / PROJECT_STATUS | 本卡红线禁改；PR-0 已预登记，状态由 PR-5 统一收口至 in-review |
| DOCUMENT_INDEX | 本卡红线禁改；PR-0 已预注册三份文档编号，本卡仅覆写桩内容 |

## 风险与后续

1. 刷新路径集成缺口需 T01 或 Wave 2 合龙修复（配方见验证记录），修复前生产模型环境下体裁节挂载不生效；建议 CI/评审优先关注。
2. PR-3 合入前偏离表节走既有 markdown_table 回退路径；合入后自动接管确定性装配，无需再改本卡代码。
3. 建议 PM 暂不定 done：待 QA 签署、PD 产品验收、GitHub CI 全量回归与跨卡集成缺口裁决后再收口。

## rc3 Part 2 补充记录（2026-12-28）

同产品检索、受保护 Prompt、企业事实准入及子项专属评分锚点。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
