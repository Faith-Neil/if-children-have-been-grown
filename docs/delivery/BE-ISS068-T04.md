为什么有这个文件：记录 BE-ISS068-T04 实际完成内容、验收证据与限制。

# BE-ISS068-T04 交付：全书蓝图、顺序滚动写作、Prompt v2、质检提示与骨架 MECE

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #64 已合入 main（`ed7dcd3`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 任务卡 | [ISS068-VOLUME-COHERENCE-RAG-DOCX](../tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md) |
| 验证记录 | [iss068-volume-coherence-rag-docx-2026-12-03](../testing/iss068-volume-coherence-rag-docx-2026-12-03.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS068-T04 |
| 代码解释 | [代码说明](../code/BE-ISS068-T04.md) |
| 验收 | 蓝图、顺序写卷、Prompt 预算、跨节承接、评分细则与事实恢复回归通过；最终封板受影响套件 168 passed, 0 failed。 |
| 项目进度 | done。PR #64 已合入 main（merge commit `ed7dcd3`），按用户/PM 本轮明确指示收口；未发布。 |
<!-- task-delivery:end -->

## 实际修改

1. 新增 `technical_blueprint.py`：12 类通用运维主题、角色判定、主题 owner、own/cross 要点、弹性表格建议、前后邻接、确定性章节记忆和目录主题撞车告警。
2. 新增 `technical_section_prompt.py`：SECTION_SYSTEM v2、块级 `PROMPT_BLOCK_CAPS`、默认 6500 字 user prompt 预算、低优先级块裁剪审计；写作提醒固定末尾，首行保留 `标题：`。
3. `technical_volume.py`：默认 sequential 写卷；`_retrieve_one` 纯检索可由单后台线程预取下一节，选材、记账、事件和写作均在主线程；逐节更新 `chapter_memory`、writing ledger 和 usage；单节/多节重生成从当前正文重建其他所有节记忆并 scoped 清理 usage。
4. `generation_orchestrator.py`：`writing_blueprints`、`document_blueprint`、`rag_usage_ledger`、`chapter_memory` 纳入草稿提交与落盘白名单。
5. `technical_digest_outline.py` / 目录重算路径：骨架 MECE 提示；撞车写入 `plan_validation.warnings`，不进 issues、不改 passed。
6. `technical_quality.py`：`find_format_defects` 与同节双份正文接入 rule 5 硬失败；列表堆砌、同质表复用、跨节高相似段落作为 rule 6 `severity=hint`，不改变 passed、不进 review titles。

## 验收证据

- `test_iss068_volume_blueprint_prompt.py` 覆盖蓝图 owner/cross、记忆渲染与重建、预算、顺序写卷、后台预取、usage scoped 清理、rule 5/6 双轨。
- `test_section_stream.py` 9 passed；parallel 测试显式设置 `ICG_VOLUME_WRITE_MODE=parallel` 保留回退路径。
- ISSUE-068 专项 + 受影响存量最终合并回归：106 passed, 0 failed。

## 有意修改的存量断言对照

| 旧断言 | 新断言 | 理由 |
|---|---|---|
| `sections.fanout.concurrency` 永远等于章内并发 cap | sequential 默认事件为 1；parallel 测试显式设置 `ICG_VOLUME_WRITE_MODE=parallel` | 用户已确认顺序写卷为默认，parallel 仅作回退 |
| Prompt 断言含“非主责叶子节不输出核心主表” | Prompt 不含主责/非主责/规划卡/主表元话术，仅保留正向表格建议 | 元话术会被模型照抄进正文 |
| ledger 断言含“严禁重复造同类表格” | 改为“确需提及前序表格时用1句话承接” | 保留不重复语义，但改正向写作指引，避免元话术 |
| SECTION_SYSTEM 旧“每章1～2张核心主表/表格不是每节必写”token | SECTION_SYSTEM v2 的“按内容量选用一张表格或一组简短列表” | 表格数量由全书主题 owner 弹性收敛，不设固定数 |
| `rag_summary.top` 被均衡展示 6 条 | 保持覆盖视图既有前 3 条契约，三路均衡逻辑不变 | 遵守 PR #63 已形成的外部消费契约 |

## 基线同步结论

PRD/ROADMAP 无影响：本卡强化既有“矩阵响应 → 分节生成 → 检查拦截 → 两卷导出”主路径，不改变里程碑或产品范围。ARCHITECTURE 已补“写作编排：顺序滚动 + 蓝图 + RAG 消费契约”。

## 限制

顺序写卷会增加整卷耗时，已按批准决策接受；真实 30B 是否稳定写出段落风仍需重启后真机验收，离线测试只证明编排、预算和审计行为。

## PR #64 合前 review 修复补充（2026-12-03）

1. 本节专属硬约束优先完整进入 Prompt；项目级约束只在剩余空间按整条补齐，不再共享字符切片，也不从“条件—否决结果”中间截断。
2. 当前节挂载评分行恢复为“评分项＋分值＋完整评分细则”并进入本节必答块，来源是目录挂载行而非随机检索。
3. 跨节移交改为确认式不变量：负责节最终必答确实保留要点时原节才承接；负责节满员或无法承接时要点回到原节，原始挂载要点不因导入上限被截丢。
4. 已挂载的 9～11 字完整要求不再套用 RAG 碎片最短长度门槛；短服务清单项仍单独归组。
5. history 的键、别名、块名、上限和裁剪阶段统一为“公司过往同类服务响应参考”；旧“写法范式”输入只作为兼容别名归一，超预算时先降 history 保底再考虑删除本标切片。
6. 最小 1800 字预算下装配器保证不返回超限 Prompt：先裁低优先级块，再压缩可压缩的提示/事实内容；硬约束不按字符硬截，确实无法满足时明确拒绝。
7. 新增回归覆盖生产路径约束优先级、评分细则、跨节溢出与去重、9～11 字条款、history 别名裁剪顺序和最小预算长度。

## PR #64 二次 review 修复补充（2026-12-03）

1. 修复长评分细则在固定 1000 字块上限内挤掉必答要点的问题：默认预算下 3 条约 350 字评分细则、当前节必答点和跨节承接点“每月提交数据库配置核查记录”均完整进入 Prompt。
2. 1800 字紧缩预算下仍先清空非 P1 可选块；必须压缩必答块时只整条取舍，评分细则与核心必答点双向保底，硬约束不按字符截断。
3. 新增结构化压缩回归，断言评分细则与必答点均不是半条截断，且核心必答点不会被整体裁空。
