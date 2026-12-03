为什么有这个文件：记录 BE-ISS068-T01 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯，PR #64 合入后按用户/PM 本轮明确指示收口为 done。

# BE-ISS068-T01 交付：格式根治与双份封堵

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #64 已合入 main（`ed7dcd3`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 任务卡 | [ISS068-VOLUME-COHERENCE-RAG-DOCX](../tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md) |
| 验证记录 | [iss068-volume-coherence-rag-docx-2026-12-03](../testing/iss068-volume-coherence-rag-docx-2026-12-03.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS068-T01 |
| 代码解释 | [代码说明](../code/BE-ISS068-T01.md) |
| 验收 | 格式根治、续写封堵与导出清洗定向测试通过；最终封板 ISSUE-068 + 受影响套件 168 passed, 0 failed，合前后端全量较 main 0 新增失败。 |
| 项目进度 | done。PR #64 已合入 main（merge commit `ed7dcd3`），按用户/PM 本轮明确指示收口；未发布。 |
<!-- task-delivery:end -->

## 实际修改

1. `technical_volume.py`：只有 `finish_reason=length` 才续写；`stop` 信任完整收尾；续写改用专用 `_CONTINUE_SYSTEM`；末尾闭合判断先剥孤立 Markdown 符号并识别 `》` 结尾；整节重写检测必须命中结构信号，纯长度不再作为独立丢弃条件。
2. `export_sanitizer.py`：统一处理表格单元格 `<br>`、引用块表格、嵌套列表、重复表头、元说明、孤立加粗与格式占位符；`find_format_defects` 只报告硬缺陷，不在导出层编造替代事实。
3. `docx_style.py`：Heading 不再引用自动编号但保留 `outlineLvl`，消除正文编号与 Word 自动编号双序号。
4. `export_service.py`：删除遗留本地 debug 写盘；评分卡注入改为通用幂等判断，去掉单项目硬编码。

## 有意修改的存量断言对照

| 旧断言 | 新断言 | 理由 |
|---|---|---|
| Heading 样式带 `w:numPr` 自动编号 | Heading 无 `w:numPr`、保留 `outlineLvl` | 编号由确认目录正文控制，避免 Word 双序号 |
| 成对与孤立 `**` 都被导出清洗删除 | 成对加粗保留，孤立 `**` 清洗 | 合法强调应进入 Word，破损 Markdown 才清除 |
| 表格 `<br>` 转真实换行 | 表格单元格 `<br>` 转“；” | 真换行会切断 Markdown 表格行并破坏 Word 表格结构 |
| 旧元说明词可通过 | 元说明、`〔指标〕`、`〔日期〕`、`〔本标对应平台〕` 属 rule 5 硬缺陷 | 模板/旧项目专属事实占位符残留不得进入正式正文，也不得静默替换事实 |
| 续写长度足够长即可丢弃 | 只有重复表头/序号重开等结构信号可判重写；新开篇句式还必须结合长度 | 防止误杀 `length` 截断后的合法续写 |

## 验收证据

- `tests/backend/test_iss068_format_and_continuation.py` 通过，覆盖 stop/length、`》` 结尾、孤立/成对 `**`、表格 `<br>`、引用块表格、元说明与占位符。
- ISSUE-068 专项与 T04 受影响存量最终合并回归：106 passed, 0 failed。

## 基线同步结论

PRD/ROADMAP 无影响：本卡实现既有导出门禁与不编造红线，不新增产品范围。ARCHITECTURE 已在 ISSUE-068 总体设计中补写作编排说明。

## 限制

离线单测证明确定性清洗与续写分支；真实 30B 的成稿效果仍需真机验收，不在本卡声称完成。

## PR #64 合前 review 修复补充（2026-12-03）

1. 表格单元格列表前缀剥离改为 `[-*]\s+` 与数字序号点号右边界，`-10℃`、`-20~60℃`、`1.5s` 不再被误改为正值或截断小数；`1) 正常条目`、`- 列表项` 仍会剥离。
2. “形成互补”从强元说明词改为上下文判定：只有同时出现本节/章节/分工/详述等写作规划上下文才删除或报缺陷；合法服务承诺句完整保留。清洗与质检共用 `is_meta_commentary_sentence`。
3. 新增回归覆盖负温度、小数时长、正常列表、合法互补服务承诺与真实章节分工元话术。
