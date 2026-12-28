为什么有这个文件：解释 BE-ISS084-T03 的实现要点、调用路径、数据流与关键边界，供复核对照。

它解决什么问题：避免只看到新增模块和 diff，却不知道偏离表为什么确定性装配、卷首索引如何定位页码、导出 QA 在何处阻断坏包，以及哪些兼容口径是有意保留。

# BE-ISS084-T03：代码解释

- 对应任务 / Issue / 交付文档：[BE-ISS084-T03](../delivery/BE-ISS084-T03.md) / [ISSUE-084](../../issues/ISSUE-084.md)
- 日期：2026-12-22；实际代码路径：`backend/bid-core/icg/domain/`、`backend/bid-core/icg/infra/`、`tests/backend/`
- 分支：`feat/iss-084-pr3-deviation-index-and-export-qa`；提交 / PR：本地交付时记录，未合入

## 改了什么以及为什么

### 1. 偏离表从“表头猜测 + 自由文本”改为确定性装配

原行为：`technical_volume.markdown_table` 依赖旧样表表头关键字判断列含义。长表头如“招标文件项目详细需求偏离说明表条款的序号及内容”含有“偏离说明”，容易被误作状态列；状态也可能直接沿用人写或推断值，存在核心条款自动负偏离风险。

新实现：`domain/deviation_renderer.py` 提供同一渲染轨：

- `template_columns`：读取 `FormRequirement.columns`，显式 `semantic_role` 永远优先；旧 `sample.headers` 只做兼容回退。
- `infer_column_semantic_role`：回退推断先看“招标 + 条款/需求/参数”的主语结构，避免长表头被“偏离说明”四字误导。
- `deviation_table_rows`：逐条取 `technical_volume._deviation_entries` 的确认目录叶子和条款 SSOT，按列角色装配 `seq / clause_no / tender_req / bid_response / deviation_status / section_page_ref / remark`。
- `_effective_status`：调用 `technical_response_distill.effective_response_type`。人工矩阵值仍优先，但核心实质性条款即使人工/矩阵为 `deviate`，也因资料缺口不允许系统直接填负偏离，导出为 `无偏离（资料缺口，须人工确认）` 并在备注列提示人工确认；非核心条款的人工负偏离不被抹掉。
- `_ledger_commitments` + `_merge_commitments`：把 `commitment_ledger` 中未拒绝、未越权、非缺证据的冻结值单向并入本标响应简述；不拿历史标书或外部项目事实填表。
- `deviations_only` 不再用旧矩阵空值提前过滤候选行；先计算 `effective_response_type`，再排除非核心且非正/负偏离的条款，核心实质性条款必入表规则不变。
- 无独立 `remark` 列且状态列表头为“偏离说明”的五列旧表，只在显示状态为正/负偏离时把 `deviation_reason`（兼容旧 `reason`）合并进该列；表头不含“说明”的显式纯状态枚举列保持只写状态。
- 只有正文命中不足的兜底池才调用既有 `technical_deviation_llm.refine_deviation_fallbacks`，并保留其门禁、缓存与审计；模型不可用仍保持确定性导出主干。

`render_deviation_table` 用于独立附件，带表题；`render_deviation_section_markdown` 用于目录中已挂载的偏离表节，返回节正文表格、不重复携带节标题。二者共享同一实现，避免第二轨。

### 2. 跨章引用从静态章号改为动态锚点

`cross_dedupe.py` 在归属节有 `task_id` 时输出：

```text
相关机制详见第 [[ref:task_id]] 节。
```

无 `task_id` 的历史数据保留静态节号回退。`export_service.section_ref_numbers` 在导出时从最新 `technical_outline` 建 `task_id -> number` 映射；它不是持久化状态，只作为渲染期 options 传入 docx 层。

`section_refs.resolve_section_refs(..., for_docx_hyperlink=True)` 的透传契约没有被破坏：真正转 Word 超链接发生在 `infra/docx_style.py`。导出服务仍用普通模式扫描一遍文本以收集 dangling anchor 审计，未知锚点在 docx 渲染层安全降级为“相关章节”，不会裸露内部标记。

### 3. Word 卷首《评标索引表》、书签与动态页码

`domain/scoring_index_docx.py` 先通过 `index_row_plan` 做确定性行计划，再由 `build_scoring_index_xml` 渲染 XML：

- 评分项来源为 `workflow.tender_digest.scoring`（兼容少数旧字段入口）。
- 技术叙述型项映射到确认目录叶子章节；多子项按叶子小节逐行展开，分值优先取子项分值。
- 同一评分项映射到多个叶子且没有任何独立子项分值时，行计划只生成一行：父分值出现一次，多个章节超链接和 `PAGEREF` 在同一行汇总，避免评委误读为重复计分。
- 章节映射优先使用 `scoring_item_id` / 子项 ID / 评分点 ID；父章归属用于避免不同评分组的局部子号误配；需求 ID 交集作为兼容回退。
- 叙述型：对应章节列是 `第 X.Y 节 标题` 的内部超链接，页码列为 `PAGEREF _Sec_X_Y \h`。
- 混合型：同一行同时指向本册技术小节和商务分册证明材料，页码列为本册 `PAGEREF` + `/ 商务分册`。
- 纯举证 / 商务项、价格项不强行指向技术正文，分别指引商务分册和报价文件 / 开标一览表。

`infra/docx_style.py` 在每个 `level <= 3` 的编号标题写入两套书签；已确认的四级标题也生成 `_Sec_*`（不改变 TOC 仍只列一至三级）：原目录 `_Toc000xxx` 不变，新增 `_Sec_*`（如 `1.2 -> _Sec_1_2`）。书签名只保留字母、数字、下划线并守 40 字符上限；重复书签自动忽略后者，避免坏 XML。

正文、列表和表格单元格里的 `[[ref:task_id]]` 由 `_linked_runs` 拆成普通 run + `<w:hyperlink w:anchor="_Sec_...">`。偏离表专用的整格 `详见第 [[ref:task_id]] 节` 还会追加 `PAGEREF` 复合域；目录页之后的卷首索引也自带 `PAGEREF`。独立附件正文没有对应 `_Sec_*` 书签时保留实时章号纯文本，不写悬空 hyperlink/PAGEREF。`settings.xml` 原有 `<w:updateFields w:val="true"/>` 保持不变，Word / WPS 打开时刷新真实页码。

### 4. 粗体保留而不是“markdown 源码残留”

`export_sanitizer.strip_literal_stars` 原先把闭合 `**短语**` 也剥成纯文本，导致评分目视锚点在 Word 里失去加粗。现在：

1. 合法闭合、长度 2～45、无换行/管道符的 `**核心短语**` 先占位保护，行首闭合引导词也不例外；
2. 单星号强调、孤立未闭合星号与行首伪标题星号仍剥离；
3. 数字间乘号如 `7*24` / `5*8` 不动；
4. SQL / 命令行通配符先按上下文占位保护，包括 `SELECT * FROM`、`count(*)`、`ls *`、`cat *.log` 与路径通配符；
5. 占位再恢复给 `docx_markdown.runs()`。

`docx_markdown.Block` 新增 `cell_xml_runs`，表格单元格不再只剩纯文本；`docx_style._table` 用这些 runs 输出原生 `<w:b/>`。因此导出 XML 里没有 markdown 双星号源码，但视觉粗体保留。

导出渲染还会把确认目录的“编号 + 标题”身份传入 `docx_markdown.blocks`。命中确认身份的标题即使带逗号、顿号或较长专名，也直接保留为正式 Heading，不参与伪标题降级和内部编号重排；该启发式只继续作用于未确认的模型生成标题。

启用卷首索引时，`technical_export_parts` 调用 `inject_scoring_scorecard(..., scoring_index_enabled=True)`，旧“评分对照节局部补丁”自动旁路，避免同一评分导航信息出现两套。

### 5. 导出 QA 与原子落盘

`domain/export_qa.py`：

- `_document_root` 重开 docx Zip，校验 `testzip()`、`word/document.xml` 存在且 XML 可解析。
- `_check_expected_headings` 对确认目录标题做按序核验。为兼容历史手工分册，整册完全没有编号标题时不反向硬套后来生成的目录；一旦出现编号标题结构，缺失或顺序不一致即阻断。
- `_check_numbering` 用父编号计数器校验同父级从 1 连续递增，识别跳号、重复/倒序和跨级悬空。
- `_check_tables_and_markers` 检查表格单元格超过 16 字的裸占位符，以及全篇 `[[ref:`、`[标:`、`[片:`、`[证:` 残留。
- `isolated_latin_warnings` 只提取左右邻近中文的孤立拉丁 token，并按四层白名单豁免：工程标识符正则、taxonomy 产品/工具词、`tech_vocab.json` 缩写、本标原文与目标产品词。返回值是审计提示，不阻断导出。

`infra/blob_store.put_blob(data, validator=...)`：

1. 计算 SHA-256 内容地址；
2. 在目标同目录创建唯一 `.tmp-*`；
3. 写入、`flush()`、`os.fsync()`；
4. 若传入 validator，对磁盘临时文件重开校验；
5. `os.replace` 原子转正；
6. 任一步失败在 `finally` 删除 `.tmp-*`。

`export_batch.render_batch` 仍先渲染全部分册，再统一写 blob；任一 validator 失败会包装为该分册的 `ExportRenderError`，整批不落盘。自定义三参数 render 的既有测试兼容保留：只有使用默认 `_render` 时才传 `options`。

## 入口和调用顺序

### 技术内部稿

1. API 导出入口进入 `ExportServiceMixin.export_technical`。
2. `technical_export_parts(workflow, title, chapter.content, model=provider)`：
   - 找形式模板 / 旧样表 / 标准五列兜底；
   - 已挂载 `deviation_table` 节原位替换为确定性表格；
   - 无挂载节时按模板 placement 决定是否正文末附加；
   - 独立附件始终用同一渲染轨生成；
   - 整册 sanitize 并扫描 dangling anchor。
3. `render_batch` 调 `_render`。
4. `_render` 调 `build_docx(..., scoring_index_xml, section_refs, confirmed_headings)`。
5. `put_blob(..., validator=docx_validator(...))` 原子落盘。
6. 独立偏离表 docx 也走同一 validator（不强制技术正文目录对照）。

### 双卷导出

1. 组装技术 / 商务 documents；每章正文先做 `sanitize_markdown`，再装配章节块并计算附件插入行号，因此合法 `[证:...]` 等内部引用不会进入通用导出 Word，`export_qa` 仍是畸形残留的硬门禁。
2. 扫描跨章锚点审计。
3. `render_batch(..., validators=docx_validators(...), render_options={volume: docx_render_options(...)})`。
4. 技术分册额外插入卷首《评标索引表》XML；商务分册不插入但仍做 docx 结构与原子落盘 QA。

## 数据与状态

- 不写新数据库表、不改 OpenAPI、不改共享 Schema。
- `workflow["technical_deviation_llm_audit"]` 仅在实际调用 LLM 兜底时更新。
- `workflow["section_ref_audit"]` 只在发现 dangling anchor 时写入；无断链时清理旧值。
- `workflow["export_qa_audit"][volume]` 记录每次 validator 的非阻断结构摘要与孤立拉丁词提示，供复核润色；硬阻断仍直接失败。
- `render_options` 与 validators 是导出期内存对象，不单独入库。
- blob 仍以内容 SHA-256 寻址；导出记录中的 `docx_sha256` 与字节内容一致。

## 关键判断与异常

- 核心条款 `deviate` 的显示是资料缺口保护，不等于删除人工矩阵值；非核心人工负偏离仍按模板 `deviate_label` 输出。
- 未知或已删除 task anchor 不暴露内部标记，导出为“相关章节”，并产生 `dangling_anchor` 审计。
- 目录缺失 / 跳号 / 内部标记 / 超长占位符属于硬阻断；拉丁普通词只属于提示。
- 历史手工分册若完全没有编号标题，跳过“对照确认目录”的缺失检查，避免把旧 simple 正文全部判死；编号结构一旦出现就严格校验。
- 临时文件校验失败绝不 `os.replace`，因此目标路径不会出现半个 docx。

## 验证与限制

实际命令和输出见[验证记录](../testing/iss084-t03-verification.md)。本说明只对应合成数据与本地验证；未覆盖真实 RAGFlow、真实内网模型、生产 MySQL、Word/WPS 人工打开后的视觉复核，以及 Wave 2 全链路联调。

## rc3 Part 2 补充记录（2026-12-28）

正文/账本/人工状态联合提炼偏离表与内审稿回执。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
