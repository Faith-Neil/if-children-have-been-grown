为什么有这个文件：登记整卷贯通写作、RAG 消费重构、事实表预填与 Word/格式根治的正式实施 Issue。

它解决什么问题：把 2026-12-01 真机样本暴露的双份正文、整卷割裂、RAG 污染、Word 标题双序号和表格退化纳入同一变更链，避免无登记直接改主路径。

# ISSUE-068：整卷贯通写作、RAG 消费重构、事实表预填与 Word/格式根治

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-068 |
| 类型 | change |
| 优先级 | P0 |
| 状态 | closed |
| 登记日期 | 2026-12-02 |
| 最后更新日期 | 2026-12-03 |
| revision | volume-coherence-rag-docx-r1 |
| 关联 Task | [BE-ISS068-T01](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t01)、[FE-ISS068-T02](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#fe-iss068-t02)、[BE-ISS068-T03](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t03)、[BE-ISS068-T05](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t05)、[BE-ISS068-T04](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t04) |
| 关联 PR | [PR #64](https://github.com/Faith-Neil/if-children-have-been-grown/pull/64)（已合并） |
| 本地验收 | 通过；最终封板受影响套件 168 passed，合前后端全量与 main 对照 0 新增失败 |
| 合入 | 已合入 main：`ed7dcd3`（2026-12-03） |
| 发布 | 未发布 |
| 交付说明 | [T01](../docs/delivery/BE-ISS068-T01.md)、[T02](../docs/delivery/FE-ISS068-T02.md)、[T03](../docs/delivery/BE-ISS068-T03.md)、[T05](../docs/delivery/BE-ISS068-T05.md)、[T04](../docs/delivery/BE-ISS068-T04.md) |
| 代码 / 流程解释 | [T01](../docs/code/BE-ISS068-T01.md)、[T02](../docs/code/FE-ISS068-T02.md)、[T03](../docs/code/BE-ISS068-T03.md)、[T05](../docs/code/BE-ISS068-T05.md)、[T04](../docs/code/BE-ISS068-T04.md) |
| 验证记录 | [iss068-volume-coherence-rag-docx-2026-12-03](../docs/testing/iss068-volume-coherence-rag-docx-2026-12-03.md) |

## 现象与证据

依据 2026-12-01 修订后的实施蓝图与 `.audit/model-io.jsonl` 离线证据（审计材料不入库）：

1. `1.1.1` 完整正文因结束符 `**` / `》` 未被闭合判断识别而误触发续写；续写请求仍使用整节 System Prompt，模型重写全节后追加成双份正文。
2. Word `Heading1-8` 样式悬挂自动编号，同时正文标题文本自带 `1.1.1`，导出后出现双序号。
3. `<br>` 在导出清洗时换成真换行切断表格行，3 行表格被合并为分号长文；成对加粗也被导出清洗删除；编辑台 `paper-markdown.ts` 不认识字面 `<br>`，往返不一致。
4. 同一章内并发写作看不到彼此产出，蓝图、滚动记忆、预算、RAG 冷却/门控/去事实化缺失，导致巡检、SLA 等主题跨节重复展开，历史标书事实污染正文。
5. 事实表预填被“无明确……”占位句锁死；真实 SLA、驻场/远程服务模式与技术栈无法进入全局事实基准，越界技术栈无法核验。
6. 目录骨架缺少 MECE 约束与主题撞车提示；元话术（主责、规划卡、主表）和旧项目专属事实占位符可能进入正文。

## 影响与分流

- 影响范围：`backend/bid-core/icg/domain/technical_volume.py`、`export_sanitizer.py`、`export_service.py`、`technical_model_extract.py`、`technical_fact_sheet.py`、`technical_verifier.py`、`technical_quality.py`、`technical_query_plan.py`、`technical_rag.py`、`writing_knowledge_prompt.py`、`generation_orchestrator.py`、`technical_digest_outline.py`、`backend/bid-core/icg/infra/docx_style.py`、前端 `paper-markdown.ts` / `CoverageView.tsx` / `shared/types.ts`、前后端测试与治理文档。
- 本次处理范围：按批准蓝图以 T01 → T02 → T03 → T05 → T04 顺序实施；每卡定向测试 0 failed 后单独提交；最高仅 in-review。
- 不处理范围：不自动合并 PR；不触碰或提交 `.audit/`；不提交 `nul` / `probe_state.json`；不承诺真实 30B 全量重写已经通过。
- 依赖：PR #63（ISSUE-067）已合入 main，当前 main merge commit 为 `a46128d`；本 Issue 分支从该 main 切出。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS068-T01](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t01) | 格式根治与双份封堵 | 后端导出清洗、docx 样式、续写合并、后端测试 | AC-01～AC-04 | done |
| [FE-ISS068-T02](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#fe-iss068-t02) | 编辑台 `<br>` 往返与目录撞车告警展示 | 前端编辑器、覆盖视图、前端测试 | AC-05～AC-07 | done |
| [BE-ISS068-T03](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t03) | 事实表预填与技术栈核验 | 事实抽取、事实表、verifier、质量规则、后端测试 | AC-08～AC-11 | done |
| [BE-ISS068-T05](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t05) | RAG 消费契约 | 查询规划、三路选材、去事实化、用量账本、后端测试 | AC-12～AC-15 | done |
| [BE-ISS068-T04](../docs/tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t04) | 全书蓝图、顺序滚动写作、Prompt v2、质检提示与骨架 MECE | 写作编排、Prompt、目录告警、质量规则、后端测试 | AC-16～AC-21 | done |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | `finish_reason=stop` 且正常收尾不续写；仅 `length` 续写且使用专用 `_CONTINUE_SYSTEM`；整节重写续写不追加，长度不得单独作为丢弃条件 | 通过（离线定向/联动测试，详见验证记录） |
| AC-02 | Word Heading 无 `w:numPr` 且保留 outline 层级；标题文本不双序号；导出保留成对加粗 | 通过（离线定向/联动测试，详见验证记录） |
| AC-03 | 表格 `<br>`、引用块表格、嵌套分组、元说明、`〔指标〕/〔日期〕/〔本标对应平台〕` 残留按规则清洗或硬缺陷检出，合法承诺句不误删 | 通过（离线定向/联动测试，详见验证记录） |
| AC-04 | 删除 export_service 残留调试日志与评分卡硬编码 | 通过（离线定向/联动测试，详见验证记录） |
| AC-05 | 编辑台字面 `<br>` 解析为 hardBreak，Markdown/doc/offset 映射往返一致 | 通过（离线定向/联动测试，详见验证记录） |
| AC-06 | 覆盖视图能展示非阻断目录主题提示 warnings，不影响 passed 语义 | 通过（离线定向/联动测试，详见验证记录） |
| AC-07 | 前端全量单测、类型检查、生产构建通过 | 通过（离线定向/联动测试，详见验证记录） |
| AC-08 | 事实表技术栈、SLA、服务模式自动预填；占位句不锁死真实值；人工非空值不被覆盖 | 通过（离线定向/联动测试，详见验证记录） |
| AC-09 | 含“未要求驻场”“不含本条”等条件排除标注的合同模板句不进入服务模式/SLA，并记入审计 | 通过（离线定向/联动测试，详见验证记录） |
| AC-10 | verifier 对本标未登记技术栈报警，对已登记技术栈不误报 | 通过（离线定向/联动测试，详见验证记录） |
| AC-11 | ledger 新增团队人数/服务模式口径并参与跨章一致性检查 | 通过（离线定向/联动测试，详见验证记录） |
| AC-12 | 查询拆解默认确定性规则，模型拆解仅显式开关启用；审计记录 query_plan_source | 通过（离线定向/联动测试，详见验证记录） |
| AC-13 | tender/materials/history 三路按预算、冷却、门控、碎片过滤、去事实化注入；每次丢弃有 decision 原因 | 通过（离线定向/联动测试，详见验证记录） |
| AC-14 | history 作为公司过往同类服务响应参考，剥离旧项目专属实体与指标，保留可复用服务机制，不携带 chunk/document ID 或逐条免责尾巴 | 通过（离线定向/联动测试，详见验证记录） |
| AC-15 | `rag_usage_ledger` 整卷清空、单节重生成排除本节后复用；检索预取线程不写 workflow | 通过（离线定向/联动测试，详见验证记录） |
| AC-16 | 默认 sequential 写作峰值并发为 1；下一节仅后台预取，section.started 在写作开始发出 | 通过（离线定向/联动测试，详见验证记录） |
| AC-17 | 滚动记忆注入上一节承接、已详述主题、已建表和已确立口径；重生成时排除目标节重建记忆 | 通过（离线定向/联动测试，详见验证记录） |
| AC-18 | SECTION_SYSTEM v2 与弹性表格指引落地；Prompt 不含主责/规划卡/主表/要求编号/[medium] 等元话术，首部保留 `标题：` | 通过（离线定向/联动测试，详见验证记录） |
| AC-19 | Prompt 预算默认 6500 字，超预算先把 history 降至 500 字保底，再压 tender/memory/cross/materials；仍不足时最后取消 history 并审计 | 通过（离线定向/联动测试，详见验证记录） |
| AC-20 | 目录主题撞车写入 warnings，不进 issues、不改 passed | 通过（离线定向/联动测试，详见验证记录） |
| AC-21 | 硬格式缺陷让 rule 5 失败；段落/表格/跨节相似温和提示只作 hint，不改变 passed | 通过（离线定向/联动测试，详见验证记录） |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响；实现既有 PRD 主链路与不编造红线，不新增业务需求 | `docs/PRD.md` 不改，理由已写入各交付说明 | volume-coherence-rag-docx-r1 / ISSUE-068 / 2026-12-03 | 已核对 |
| ROADMAP | 无影响；不改变里程碑、优先级或发布顺序 | `docs/ROADMAP.md` 不改，理由已写入各交付说明 | 同上 | 已核对 |
| ARCHITECTURE | 有影响；已补“写作编排：顺序滚动 + 蓝图 + RAG 消费契约” | `docs/ARCHITECTURE.md` | 同上 | 已同步 |
| TASK_BOARD | 有影响；五张 ISS068 卡已全部随 PR #64 收口为 done | `docs/TASK_BOARD.md` | 同上 | 已同步 |
| PROJECT_STATUS | 有影响；已登记 ISSUE-068 合后 closed 状态 | `docs/PROJECT_STATUS.md` | 同上 | 已同步 |
| DOCUMENT_INDEX | 有影响；Issue、任务卡、交付、代码与验证记录均已登记 | `docs/DOCUMENT_INDEX.md` | 同上 | 已同步 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-02 | volume-coherence-rag-docx-r1 / in-progress | 已按批准蓝图登记 Issue、五张任务卡与看板；下一步实施 T01 | 用户批准实施蓝图；SWE-2.1 |
| 2026-12-03 | volume-coherence-rag-docx-r1 / in-review | T01→T02→T03→T05→T04 已实现并本地提交；专项与受影响套件 106 passed；治理文档补齐，等待最终全量对照与 PR | 验证记录；SWE-2.1 |

| 2026-12-03 | volume-coherence-rag-docx-r1 / in-review | PR #64 Devin Review 检出的表格负值、互补句误删、约束挤压、评分细则、跨节移交、9～11 字过滤、SLA 占位、DMZ 误识别、最小预算与 history 别名问题已在同一分支修复并补回归；状态仍最高 in-review，不合并 PR | PR #64 review；SWE-2.1 |

| 2026-12-03 | volume-coherence-rag-docx-r1 / in-review | 二次 Devin Review 检出的评分细则挤占必答要点、Oracle19c 粘连版本漏识别已在同一分支修复并补回归；状态仍最高 in-review，不合并 PR | PR #64 second review；SWE-2.1 |

| 2026-12-03 | volume-coherence-rag-docx-r1 / in-review | 三轮 Devin Review 检出的版本后缀吞噬、历史 span 净化、必答/评分组合与事实恢复问题已修复；状态仍最高 in-review，不合并 PR | PR #64 third review；SWE-2.1 |

| 2026-12-03 | volume-coherence-rag-docx-r1 / in-review | 封板补丁修复历史参考净化跨行吞掉下一行编号；4 条长评分细则下事实恢复旧 review 项复核为已闭环；状态仍最高 in-review，不合并 PR | PR #64 final patch；SWE-2.1 |

| 2026-12-03 | volume-coherence-rag-docx-r1 / closed | PR #64 已合入 main（merge commit `ed7dcd3`）；按用户/PM 本轮明确指示将 BE-ISS068-T01、FE-ISS068-T02、BE-ISS068-T03、BE-ISS068-T05、BE-ISS068-T04 标为 done 并关闭 Issue；未发布 | 用户本轮合后收口指令 / PR #64 merge commit |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-03，离线门禁通过；PR 合入后按用户/PM 指示收口，状态 closed。
- 验证方式、通过及失败项、未覆盖范围：封板补丁后 ISSUE-068 + 受影响存量 168 passed；合前最后一次后端全量 82 failed / 1686 passed，82 个失败均为 main 存量且 0 新增；OpenAPI 0 漂移；前端 tsc/build/test 通过。最终以 `docs/testing/iss068-volume-coherence-rag-docx-2026-12-03.md` 为准。
- 六份基线同步与互链复核：已核对，DOCUMENT_INDEX/TASK_BOARD/PROJECT_STATUS/ARCHITECTURE 均已同步。
- PR 状态：[PR #64](https://github.com/Faith-Neil/if-children-have-been-grown/pull/64) 已合并；Devin Review 合前问题已在同一分支修复并完成回归对照。
- 合入提交与日期：`ed7dcd3`，2026-12-03。
- 发布版本与日期：未发布。
