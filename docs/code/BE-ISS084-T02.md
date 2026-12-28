为什么有这个文件：解释 BE-ISS084-T02（PR-2 评分镜像大纲 + 蓝图体裁/篇幅预算 + L2 分体裁目视锚定 Prompt）的实现要点与关键路径，供复核对照。

它解决什么问题：镜像树生成、体裁节挂载、篇幅预算与分体裁 Prompt 横跨六个既有模块，复核者需要一份按执行顺序排列的地图，以及跨卡集成边界的精确说明。

# BE-ISS084-T02 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T02 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务卡 | [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t02) |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |

## 数据流总览

```
build_digest(workflow)                       form_requirements（T01 产出）
        │                                          │
        ▼                                          ▼
select_outline_mode ──► scoring_mirror? ──► build_scoring_mirror_tree
   （topic 回退+原因）         │                ├─ Step1 评分表原顺序骨架（L1/L2 镜像，零幻觉）
        │                      │                ├─ Step2 T-xx 归位（cross_refs 直挂 → 零信号独立章 → 模型/自动挂载）
        │                      │                └─ Step3 体裁节挂载（承诺函入评分章末/偏离表卷首末/商务封装入清单）
        │                      ▼
        │              build_from_mounts（元数据七键向 headings+tasks 双向传播；
        │                      │           体裁节排除在 auto_mount_remaining 与 validate_plan 之外）
        │                      ▼
        │              technical_outline 落盘（outline_mode/reason/headings/tasks）
        │                      │
        │        ┌─────────────┼──────────────────┐
        │        ▼             ▼                  ▼
        │   replace_outline  build_document_blueprint   write_volume/_draft_one
        │   （保存继承七键    （体裁调度字段 +          （分体裁 System + P1 目视锚点块
        │    防洗空+正文      15% 余量篇幅预算            + 承诺函模板约束块 + 偏离表
        │    迁移保留）       65%分值+35%√密度）           延迟确定性装配 ImportError 软解耦）
        └─ topic 模式：完全走既有 outline_two_stage/apply_response_plan，零行为变化
```

## 1. `domain/scoring_mirror_outline.py`（新增 575 行）

### 模式选择 `select_outline_mode(workflow, requested_mode=None)`

- 技术可写评分项口径：`volume ∈ {"", "technical"}` 且 `response_mode ∈ {"narrative", "hybrid"}`（`TECHNICAL_VOLUMES`/`NARRATIVE_MODES` 常量）；`_source_order` 记录原序保证镜像保序。
- 细分判定 `detailed`：`len >= 2`，或 `len == 1` 且该唯一项显式 `sub_items >= 2`（单一综合项带层级子项仍有镜像价值）；`non_detailed_scoring_method`（最低价法信号）一票否决。
- 优先级：人工 `topic` > 镜像（detailed 且非最低价法）> 自动回退 `topic`（写用户可读原因）。

### 镜像树 `build_scoring_mirror_tree(workflow, digest, model=None)`

- **标题规范化**：`normalize_scoring_title` 只剥分值括号（含全角/半角、满分前缀）与序号前缀，绝不改写业务词——评委在评标办法里看到的原词即章节名。
- **子项叶映射**：`_sub_items` 只读 T01 预冻结的显式 `sub_items`（`points` 是得分要点证据，不冒充子项层级）；裸 `sub_id` 命名空间化为 `group_id.sub_id` 防跨组撞号。子项数与要点数一致且无显式 refs 时 zip 保序一一对应。
- **结构化执行叶**：无子项时创建 `{评分项}实施安排` 叶，`refs` 取该组全部要点 id（或组 id 兜底），保证叶子挂载不变量与校验一致性。
- **零信号独立章** `_independent_tech_refs`：对每个 T-xx 计算与全部评分叶语境（剥通用骨架词后）的 dice 相似度，完全零重叠才预置拆出——背景类（`_BACKGROUND_HINT`）≥2 条前置「项目理解与总体实施方案」，其余后置「技术保障与合规响应」；不足 2 条背景时全部归后置。有任何相似信号的条款仍走模型/自动挂载，避免词表脆性误拆。
- **体裁节挂载（Step 3）**：
  * `_matches_scoring` 双通道：`linked_scoring_ids`（S 编号）与 `_linked_scoring_keys`（评分项原词，经 `normalize_scoring_title` 归一比对）——兼容 T01 备注桥接在 digest 回填前后的两种形态。
  * 承诺函节点携带 `form_template`（完整模板对象），插入位置用「一级章结束」边界判定（下一个 L1 或序列尾），插入后统一 `_numbered` 重排编号；`mirror_key`（`group_id::position`）是内部稳定键，挂载反查不靠标题。
  * `_deviation_first` 从 `format_order`/`position`/`order_hint`/`fill_rules.format_order` 识别「首章/卷首」语义决定偏离表前置或后置。
  * `_remember_packaging_form` 幂等（按 template_id 去重）写 `form_compliance_checklist`，商务/封装文书绝不进技术目录。
- **挂载与校验收口**：
  * 模型归类 `_model_tech_mounts` 用 `{**digest, "scoring": []}` 的裁剪 digest——评分编号不进模型输入（骨架已锁定），模型只做 T-xx 语义归叶；异常捕获落 `scoring_mirror_mount_fallback`，绝不吞错也不阻塞确定性兜底。
  * `build_from_mounts` 之后：单评分行拆多子项但 evidence 只有一条时，空 `response_points` 的任务用子项 criteria/组 parent_summary 播种（≤300 字），叶子不被误报空任务。
  * `unmounted_digest_refs` 按镜像叶已挂 rid 重算剔除，`issues` 同步重写，`validation.passed` 与目录事实一致。
  * 体裁节预置 word_budget（承诺函 400/650/900、偏离表全零）并同步进 task。

## 2. `domain/technical_digest_outline.py`（+48 行）

- `plan_technical_outline` 在 `build_digest` 后即做模式选择（在模型可用性判断之前——镜像骨架不需要模型）；`outline_mode`/`outline_mode_reason` 写 workflow 供落盘；镜像成功路径清错误记录、置 `outline_source="scoring_mirror"`。镜像未产出 headings 时（理论兜底）自然跌落既有模型/规则路径，topic 模式零行为变化。
- `build_from_mounts`：元数据七键从 skeleton 节点向 heading 与 task 双向传播；`auto_mount_remaining` 只对非体裁节 headings 兜底（承诺函/偏离表节不承受条款挂载）；`validate_plan` 的校验任务集排除「无挂载要求且为体裁节」的任务（体裁节空挂载是设计语义，不是校验缺口）。

## 3. `domain/technical_outline.py`（+48 行）

- `_fill_technical_outline` 落盘字典新增 `outline_mode`/`outline_mode_reason`（读 workflow，缺省 topic）。
- `replace_outline`：
  * 继承链 `previous_by_task`（task_id 优先）→ `previous_by_title`；七键逐键继承——显式传入非空值优先，传入空/缺省才继承；显式传空字符串/空列表无法继承属有意为之（清空语义）。
  * `validate_plan` 重算时同样排除纯体裁节（与 build_from_mounts 口径一致）。
  * 落盘 `outline_mode` 从 previous 继承（人工重排不改模式事实）。
- `workspace_fields`：`stored.outline_mode` → `workflow.outline_mode` → `"topic"` 三级回退——存量项目无此字段读时推断 topic（任务卡禁令：绝不强行重排覆盖已确认旧目录）。

## 4. `domain/technical_blueprint.py`（+243 行）

### 篇幅预算 `assign_word_budgets` 的执行顺序

1. 每叶先算 `req_ids`/`req_count`/`leaf_score`（显式 `score_weight` 百分比优先，否则累加挂载行 score 原始分）。
2. `score_weight` 输出百分比：显式值直接透传；原始分按显式总分归一；无分值None。
3. 体裁节配额先锁定（承诺函定额、偏离表零），从 `usable` 中扣除承诺函固定额度后剩余才参与叙述节分配。
4. 容量读取优先级：参数 `total_words`/`page_cap` → workflow 结构化字段（`technical_word_cap` 等五个候选键）→ `_tender_page_cap` 原文句型（双向两种语序，必须含技术卷限定语境）→ 基准容量 `narrative数 × 1600 + 承诺函定额`。
5. 合成权重：`s_i` 分值权重归一（无分值给 `0.35/N` 保底），`d_i = sqrt(req_count)` 归一，`w_i = 0.65 s_i + 0.35 d_i` 再归一；target 步进 50、clamp [800, 3200]，min=0.8×、max=1.15×。
6. 审计字典（容量来源/总量/可用/叙述/承诺函额度）挂 `document_blueprint["budget"]`——`document_blueprint` 已在 `VOLUME_DRAFT_KEYS`，随草稿落盘零额外接线。

### 体裁调度字段

- `_find_form_requirement`：template_id 精确匹配优先，失配回退 genre 首个匹配（镜像节 template_id 与形式库必须同源，回退是兼容保险）；`_form_prompt_payload` 提取称呼/承诺事项/结语/签章栏/签章规则/scope_mode 紧凑载荷，空值键不输出。
- `outline_theme_collisions` 豁免：≥2 个 distinct scoring_item_id 的同主题命中视为镜像设计语义，不报「主题重复」。

## 5. `domain/technical_section_prompt.py`（+148 行）

- `【评分目视锚点】`块构造 `_visual_anchor_block`：genre ∈ narrative/structured_table 且 required_phrases 非空才输出；权重百分比取自蓝图 `score_weight`；位置硬约束三选一写死在指令文本（编号子标题示例用真实节号 + 首要素前 18 字）；`_rubric_action_guidance` 按 excellent/high/full → tiers[0] → deductions 触发项 → zero_redlines[0] → 任意非标量键 的优先序提取，截断 150 字。
- `【承诺函模板约束】`块 `_commitment_template_block`：form_requirement 载荷为空不出块；承诺事项逐条 ≤100 字 ≤8 条；签章规则字典扁平化 ≤4 键。
- 两块均注册 P1（caps 450），`build_section_prompt` 的条件注入在裁剪流水线之前——DROP_STAGES 不触碰 P1。
- `COMMITMENT_LETTER_SYSTEM` 关键约束：致送称呼/分条/特此承诺/签章留空槽四要素；T2 占位符与 T3 禁令措辞枚举写死在 System（与 ISSUE-083 承诺分级一致）；`section_system_for_genre` 是唯一切换入口。

## 6. `domain/technical_volume.py`（+267 行）

- `find_samples` 薄封装：`_form_deviation_samples` 把 form_requirements 的 deviation_table 记录转旧样表契约（title/headers/mode/scope/file_id + `form_template` 原对象）；有形式库直接返回，否则走既有扫描——历史项目零回归。
- `render_deferred_deviation_sections`：
  * 模块级 `try: from icg.domain.deviation_renderer import ...except ImportError: None`——PR-2/PR-3 任意合入顺序，ImportError 永不阻塞主流程。
  * 输入 `content` 是「偏离表装配前」的全书正文（`preamble + _assemble`），保证 SSOT 单向提炼自本标正文。
  * 逐节渲染，单节异常落 `deviation_render_error` 审计继续其他节；返回 `(bodies, audits)` 由 write_volume 注入装配。
- `_draft_one`：genre == deviation_table 的叶直接跳过检索与自由写作（审计 `skipped: deviation_deferred`）；commitment_letter 构造合成主行（title + form 上下文）走完整检索/Prompt/Evidence Gate 链路。
- `_section_profile(weight, target_words, rendering_genre)`：体裁节一律 `SECTION_BRIEF_CALL`；叙述节按预算阈值 CORE/NORMAL/BRIEF。
- `export_parts`：`_deviation_table_markdown` 同样软解耦（`template_from_legacy_sample` 兼容旧扫描样表）；`_inline_table_already_rendered` 按表头行指纹检测正文已渲染的节内偏离表，文末不再重复拼接。

## 7. `domain/outline_orchestrator.py`（+2 行）

- `plan` 端点：`payload.outline_mode` 非空即写 `workflow["outline_mode_preference"]`——下次重跑目录时 `select_outline_mode` 尊重人工选择。不校验取值（`scoring_mirror` 之外一律按 topic 语义处理），前端 PR-5 负责 Segmented 收口。

## 跨卡集成边界（如实声明）

`tender_orchestrator.py`（T01 独占）两条路径消费 `plan_technical_outline`：

1. **`apply_technical_outline`（解析事务内）**：传完整 workflow（form_requirements 已在同事务先合并），镜像树体裁节挂载完整，`outline_mode` 随落盘字典持久化。**本路径功能完整。**
2. **`_refresh_technical_outline_unlocked`（锁外模型重跑/人工重建）**：草稿拷贝只有 requirements/files/technical_sidecars/response_tasks/technical_facts/technical_promises/tree_model 七键，缺 `form_requirements`/`tender_digest`/`outline_mode_preference`；写回时 `technical_outline` 字面量未含 `outline_mode`/`outline_mode_reason`。**后果**：生产模型环境下刷新路径会覆盖掉事务内的完整版本（体裁节丢失、模式元数据丢失）。修复配方（T01 文件内约 4 行）：
   - 草稿拷贝增加 `"form_requirements": list(workflow.get("form_requirements") or [])` 与 `"outline_mode_preference"`；
   - 写回字面量增加 `"outline_mode": draft.get("outline_mode") or "topic"` 与 `"outline_mode_reason"`，或把两键回拷 actual 根级。

本卡严格遵守文件互斥红线未触碰该文件；已在交付文档与验证记录同步声明，建议 T01 修订或 Wave 2 合龙实施。

## 反过拟合自查

- 生产代码零样本专名、零固定表名、零行业分支：执行叶标题取评分项语境通用语义，独立章标题无行业词，页数上限识别只命中「技术标/技术分册…不超过 N 页」通用句型。
- 测试样本全合成虚构（运维/平台/租赁形态对照只取结构特征：评分子项层级、承诺函四要素、偏离表列拓扑）。

## rc3 Part 2 补充记录（2026-12-28）

同产品检索、受保护 Prompt、企业事实准入及子项专属评分锚点。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
