为什么有这个文件：把 ISSUE-068 的整卷贯通写作、RAG 消费重构、事实表预填与 Word/格式根治拆成五张可验收任务卡。

它解决什么问题：约束执行顺序、范围、依赖和验收证据，防止跨卡混杂、漏测或未经签署标 done。

# ISS068-VOLUME-COHERENCE-RAG-DOCX：整卷贯通写作、RAG 消费、事实预填与格式根治

日期：2026-12-02。关联 [ISSUE-068](../../issues/ISSUE-068.md)。分支 `feat/iss-068-volume-coherence-rag-docx`；关联 [PR #64](https://github.com/Faith-Neil/if-children-have-been-grown/pull/64) 已合入 main（merge commit `ed7dcd3`）。PR #63（ISSUE-067）已合入 main（merge commit `a46128d`），本任务组基于该 main。

执行顺序固定为 **T01 → T02 → T03 → T05 → T04**。每张卡完成后先跑定向测试并要求 0 failed，再逐文件暂存形成干净本地 commit；严禁触碰或提交 `.audit/`，严禁裸 `git add -A`，严禁提交 `nul` / `probe_state.json`。实施期间不自动合并 PR，所有卡最高只到 in-review；PR #64 合入后，用户/PM 于 2026-12-03 明确指示合后收口，五张卡均已标 done。

<a id="be-iss068-t01"></a>

## BE-ISS068-T01 · 格式根治与双份封堵

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 依赖 | PR #63 已合入 main；本卡为后续后端卡共同格式与续写基线 |
| PRD / 架构出处 | 主路径「分节生成 → 编辑锁定 → 检查拦截 → 两卷导出」；导出前确定性净化与不编造红线 |
| 完成时交付 | [../delivery/BE-ISS068-T01.md](../delivery/BE-ISS068-T01.md) |
| 代码解释 | [../code/BE-ISS068-T01.md](../code/BE-ISS068-T01.md) |

范围：删除 Word Heading 自动编号；修正 `_CLOSE_END` 与 stop/length/未知 finish_reason 的续写分支；续写改用 `_CONTINUE_SYSTEM`；新增结构信号驱动的 `_continuation_is_fresh_section` 且长度不得单独作为丢弃条件；新增 `unwrap_quoted_tables`、`normalize_table_cell_breaks`、`strip_model_meta_commentary`、`normalize_list_structure`、`find_format_defects`；`normalize_markdown_noise` 支持表格内 `<br>` 转“；”与 `keep_bold`；`sanitize_markdown` 前置表格修复；移除评分卡硬编码与 export_service 调试日志。

候选文件：`backend/bid-core/icg/infra/docx_style.py`、`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/export_sanitizer.py`、`backend/bid-core/icg/domain/export_service.py`、`tests/backend/test_iss068_format_and_continuation.py`、受影响存量测试。

可验证验收：

- [x] stop 且以 `**` 或 `》` 收尾不续写；length 才续写且 system 为 `_CONTINUE_SYSTEM`。
- [x] 正常 length 截断后续写保留；结构重写信号（重复表头/序号重开/新开篇且足够长）才丢弃续写。
- [x] 表格 `<br>`、引用块表格、嵌套分组、元说明与伪引用按规则清洗；`因招标文件未明确巡检频次，我司按每月一次执行` 保留。
- [x] `find_format_defects` 检出 `〔指标〕` / `〔日期〕` / `〔本标对应平台〕` 残留但不静默改写。
- [x] 表格负值/小数（`-10℃`、`-20~60℃`、`1.5s`）不被当作列表前缀剥离；正常编号列表仍清洗。
- [x] “形成互补”仅在章节分工/写作规划上下文删除，合法服务承诺句保留且清洗/质检共用同一判定。
- [x] OOXML 中 Heading 无 `w:numPr`、保留 outlineLvl；docx 有 `<w:b/>` 加粗 run 且无 `**` 文本。

<a id="fe-iss068-t02"></a>

## FE-ISS068-T02 · 编辑台 `<br>` 往返与目录撞车告警展示

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 4 小时 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 依赖 | [BE-ISS068-T01](ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t01) 完成后开工；PR #60/63 编辑器映射与覆盖视图基线 |
| PRD / 架构出处 | 编辑台所见即所得单向数据真相源；覆盖视图告警如实展示 |
| 完成时交付 | [../delivery/FE-ISS068-T02.md](../delivery/FE-ISS068-T02.md) |
| 代码解释 | [../code/FE-ISS068-T02.md](../code/FE-ISS068-T02.md) |

范围：`paper-markdown.ts` 只把字面量 `<br>` 映射为 hardBreak 并保证 Markdown/doc/offset 往返；`shared/types.ts` 的 plan validation 增加 `warnings?: string[]`；`CoverageView.tsx` 以 `data-testid="plan-theme-warning"` 的 info Alert 展示目录主题提示，不改变 passed 语义。

候选文件：`frontend/web/src/editor/paper-markdown.ts`、`frontend/web/src/shared/types.ts`、`frontend/web/src/project/CoverageView.tsx`、`frontend/web/tests/unit/paper-markdown.test.mjs`、`frontend/web/tests/unit/paper-offset-mapping.test.mjs`。

可验证验收：

- [x] 单元格 `a<br>b` 解析为 hardBreak，`docToMarkdown(markdownToDoc(x)) === x`。
- [x] `<br>` 后 ProseMirror 位置映射到 `<br>` 后偏移；`<br/>` 等变体不被误改。
- [x] warnings 用 info Alert 展示且不进错误/阻断语义。
- [x] `pnpm --dir frontend/web test`、`pnpm --dir frontend/web exec tsc -b --noEmit`、`pnpm --dir frontend/web build` 全部通过。

<a id="be-iss068-t03"></a>

## BE-ISS068-T03 · 事实表预填与技术栈核验

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 5 小时 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 依赖 | [FE-ISS068-T02](ISS068-VOLUME-COHERENCE-RAG-DOCX.md#fe-iss068-t02) 完成后开工；既有事实表、ledger、verifier 基线 |
| PRD / 架构出处 | 全局项目事实表为全书最高事实基准；不编造与越界技术栈核验 |
| 完成时交付 | [../delivery/BE-ISS068-T03.md](../delivery/BE-ISS068-T03.md) |
| 代码解释 | [../code/BE-ISS068-T03.md](../code/BE-ISS068-T03.md) |

范围：`absorb_model_facts` 拒绝占位句锁死真实值；新增 `technical_fact_prefill.py`（通用 STACK_VOCAB、技术栈抽取、SLA/服务模式抽取、条件条款排除审计）；事实表 `tech_route`、`sla_response`、`on_site_staff` 预填与空人工值回落；verifier 越界技术栈告警；ledger 新增 team_size/service_mode 口径；质量规则补日期季度与耗时 token。

候选文件：`backend/bid-core/icg/domain/technical_model_extract.py`、`backend/bid-core/icg/domain/technical_fact_prefill.py`、`backend/bid-core/icg/domain/technical_fact_sheet.py`、`backend/bid-core/icg/domain/technical_verifier.py`、`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/technical_quality.py`、`tests/backend/test_iss068_fact_prefill.py`。

可验证验收：

- [x] 粘连写法 `DB210.1`、`Oracle11G` 等能规范化抽取，最多 12 个且按首次出现顺序。
- [x] 先占位后真实 SLA 时最终取真实值；人工非空值不被覆盖；空人工值回落自动值。
- [x] 含“未要求驻场”“不含本条”等条件排除标注的合同模板句不进 `on_site_staff`，并记入 `fact_prefill_audit.skipped_conditional`。
- [x] verifier 对未登记 MySQL 报警，对已登记 AIX 不报。
- [x] team_size/service_mode 进入账本与跨章一致性检查。
- [x] `DMZ` 不误识别为达梦；`DM8`、`DB210.1`、`Oracle11G` 等粘连版本仍正确识别。
- [x] 旧 `technical_facts` 或冻结快照中的 SLA 占位句不屏蔽后序真实响应时限，人工非空值优先级不变。

<a id="be-iss068-t05"></a>

## BE-ISS068-T05 · RAG 消费契约

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 依赖 | [BE-ISS068-T03](ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t03) 完成后开工；PR #63 检索来源展示兼容基线 |
| PRD / 架构出处 | 知识库依据可追溯、多租户隔离、不编造；历史标书作为公司过往同类服务响应参考，复用成熟机制但剥离旧项目专属事实 |
| 完成时交付 | [../delivery/BE-ISS068-T05.md](../delivery/BE-ISS068-T05.md) |
| 代码解释 | [../code/BE-ISS068-T05.md](../code/BE-ISS068-T05.md) |

范围：查询拆解默认确定性规则；新增 `retrieve_raw_for_section` 与 `technical_rag_consume.py`，实现三路选材、碎片过滤、门控、冷却、故障案例一次性配额、history 去事实化、预算与 injected 决策审计；`writing_knowledge_prompt.neutralize_history_excerpt`；`rag_summary.injected_counts`；检索预取保持纯函数不写 workflow。

候选文件：`backend/bid-core/icg/domain/technical_query_plan.py`、`backend/bid-core/icg/domain/technical_rag.py`、`backend/bid-core/icg/domain/technical_rag_consume.py`、`backend/bid-core/icg/domain/writing_knowledge_prompt.py`、`tests/backend/test_iss068_rag_consumption.py`。

可验证验收：

- [x] 同一产品简介连续 5 节最多注入 2 节，其余记 cooldown；无关节记 gated。
- [x] history 中 MySQL 5.7、30分钟、2024年3月等字面量去事实化后消失；低价值切片记 low_value。
- [x] 格式表残片与短标题碎片被过滤且记录 fragment。
- [x] `rag_audit.top` 三路均衡兼容 PR #63 语义；`injected_counts` 为纯增量 key。
- [x] 单节重生成时 usage 排除本节自己的记录。

<a id="be-iss068-t04"></a>

## BE-ISS068-T04 · 全书蓝图、顺序滚动写作、Prompt v2、质检提示与骨架 MECE

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 8 小时 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 依赖 | [BE-ISS068-T05](ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t05) 完成后开工；T01/T03/T05 的格式、事实与 RAG 消费基线 |
| PRD / 架构出处 | 端到端主业务路径「矩阵响应 → 分节生成 → 检查拦截 → 两卷导出」；跨节一致性与不重复但允许精准承接 |
| 完成时交付 | [../delivery/BE-ISS068-T04.md](../delivery/BE-ISS068-T04.md) |
| 代码解释 | [../code/BE-ISS068-T04.md](../code/BE-ISS068-T04.md) |

范围：新增 `technical_blueprint.py` 与 `technical_section_prompt.py`；`write_volume` 默认 sequential，下一节后台纯预取，主线程选材/记账/写作；单节/多节重生成重建记忆与 usage；`document_blueprint`、`writing_blueprints`、`rag_usage_ledger` 纳入草稿白名单；SECTION_SYSTEM v2 与预算裁剪；目录骨架 MECE 提示与撞车 warnings；rule 5 硬格式缺陷、rule 6 温和提示。

候选文件：`backend/bid-core/icg/domain/technical_blueprint.py`、`backend/bid-core/icg/domain/technical_section_prompt.py`、`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/generation_orchestrator.py`、`backend/bid-core/icg/domain/technical_digest_outline.py`、`backend/bid-core/icg/domain/technical_quality.py`、`tests/backend/test_iss068_volume_coherence.py`。

可验证验收：

- [x] sequential 峰值并发为 1；第 2 节 prompt 含第 1 节 tail 和“前文已详述”承接；parallel 开关保留旧路径。
- [x] 跨节主题要点进“他节详述”，主题拥有者导入同主题要点且不改动挂载覆盖事实。
- [x] Prompt 不含主责/非主责/规划卡/主表/要求编号/[medium]，首行保留 `标题：`，预算审计 user_chars 不超过 6500；history 先降至 500 字机制保底，可裁块仍不足时最后取消。
- [x] `rag_usage_ledger`、`document_blueprint`、`writing_blueprints` 经 `_apply_technical_volume` 落盘。
- [x] 撞车告警进 warnings 不进 issues；rule 5 硬缺陷失败，rule 6 温和提示不改变 passed。
- [x] 本节专属废标条件优先完整进入 Prompt；项目级约束按整条填充剩余空间，不产生半句截断。
- [x] 当前节挂载评分行在必答块包含评分项、分值与完整评分细则。
- [x] 跨节移交经负责节最终必答确认；负责节满员时要点留在原节，去重场景仍全卷至少一处完整存在。
- [x] 9～11 字已挂载完整条款不被 RAG 碎片门槛过滤；最小 1800 字预算不返回超限 Prompt。
- [x] history 旧别名“写法范式”统一归一，500 字保底先于本标切片删除生效。

### PR #64 二次 review 补录验收

- [x] 默认 6500 预算下，3 条约 350 字评分细则、当前节必答点与跨节承接点均完整进入 Prompt，不再被固定 1000 字必答块上限挤丢。
- [x] 1800 字紧缩预算仍不超上限；必答块只整条取舍，核心必答点不裁空，硬约束不按字符截断。
- [x] `Oracle19c` / `Oracle 19c` / `Oracle12c` / `Oracle11G` 正常识别并参与事实表与正文核验；`DMZ`、`OracleLinux` 不误报。

### PR #64 三轮 review 封板补录验收

- [x] 字母版本后缀仅适用于 Oracle 等明确产品且紧贴数字；PostgreSQL/MySQL/Oracle 后跟空格缩写不被吞。
- [x] 历史参考净化按原文 span 倒序替换，`Oracle 19C`、粘连与多空格变体均可净化。
- [x] 紧缩预算优先保留可行的必答点+评分细则组合；释放余量按完整字段行恢复项目事实。

### PR #64 封板补丁补录验收

- [x] 历史片段 `巡检对象：Linux\n1. 检查系统日志` 净化后保留换行与编号，仅替换 `Linux` 原文 span。
- [x] 4 条长评分细则触发紧缩预算时，项目事实完整字段行恢复、审计 `blocks/trimmed` 同步且总长不超 1800。

### 合后收口记录

- 2026-12-03：PR #64 已合入 main（merge commit `ed7dcd3`）；按用户/PM 本轮明确指示，T01～T05 均为 done，ISSUE-068 closed；未发布。
