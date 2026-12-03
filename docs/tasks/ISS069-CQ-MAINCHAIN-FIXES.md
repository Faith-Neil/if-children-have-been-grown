为什么有这个文件：把 ISSUE-069 的四张修复卡拆成可独立验收的任务卡（定稿结构，替代初稿五卡）。

它解决什么问题：让每张卡有明确输入、精确路径、验收口径与回归断言，避免治理割裂。

# ISS069-CQ-MAINCHAIN-FIXES：重庆中烟真机验收主路径精准修复任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-069](../../issues/ISSUE-069.md) |
| 登记日期 | 2026-12-04 |
| 版本 | r2（T01-T04 定稿；二级子标题分流 [ISSUE-070](../../issues/ISSUE-070.md)） |

定稿裁决：矩阵停自动填充严守 SSOT；缓存采用版本标记+完整性门禁+重解析提示，不自动清数据。

<a id="be-iss069-t01"></a>
## BE-ISS069-T01：解析层评分表确定性抽取、完整性门禁与业务系统介绍结构化

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS069-T01 |
| 状态 | in-progress |
| 输入 | 取证：22-28 页零抽取、score 全 null、`_noise`/`DROP` 误杀、兜底盲标 scoring；招标原文交叉评审：数据行无评分关键词、14 分父项+7×(0-2分) 子项、7 分质保父项+子项、商务/技术部分须区分、系统介绍跨 45-48 页、30MB/月在 48 页、5个以内接口开发在 49 页 |
| 目标 | 表头状态机确定性抽取评分表（全/半角括号、空格兼容）；完整性门禁+版本标记；业务系统介绍按标题边界结构化 |
| 涉及路径 | `backend/bid-core/icg/domain/technical_clause_extract.py`、`technical_fact_prefill.py`、`technical_fact_sheet.py`、`technical_digest.py`、`parse_jobs.py`、`tender_orchestrator.py` |
| 验收 | AC-01～AC-06 |
| 依赖 | 无 |

实施要点：
1. `_SCORE_VALUE`/`_SCORING_HINT`/`_SCORING_REVIEW_HINT`（`独立评审|横向对比|得N分`）/`_OBJECTIVE_ONLY` 正则族，全/半角括号与数字空格兼容；表头状态机（`in_scoring_table`+`part_context`），状态内数据行命中分值形态即抽，商务部分排除。
2. 层级还原：父项分组行+子项各自成行且 score_item 带父上下文（覆盖 14 分服务方案 7 子项与 7 分质保子项）。
3. `_scoring_exempt` 精准豁免 DROP；`_kept`/`split_subjective` 不再盲标 scoring；`EXTRACTOR_VERSION` 落盘。
4. `completion_for` 评分覆盖与 pages_read/chunks_attempted 门禁进降质消息；parse_review 版本提示（不自动清数据）。
5. `extract_business_systems`：标题边界读取（上限 150 行），量化指标全技术需求章扫描，接口正则兼容 `5个以内接口开发`；泛化词不入 facts。
6. digest 评分组聚合只收 score_item+score 双非空行。

<a id="be-iss069-t02"></a>
## BE-ISS069-T02：条件性驻场条款整条级豁免堵漏与挂载联动

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS069-T02 |
| 状态 | ready |
| 输入 | 取证：句号切分绕过 `_CONDITIONAL_CLAUSE`；招标原文交叉评审：6.2 条跨两段三句，豁免尾注在第二段末尾 |
| 目标 | 整条级豁免作用域（编号条款段内任一尾注命中即整段排除）；不误伤第五章真实服务模式/SLA |
| 涉及路径 | `backend/bid-core/icg/domain/technical_fact_prefill.py`、`technical_clause_extract.py`、`technical_outline.py` |
| 验收 | AC-07～AC-10 |
| 依赖 | 无 |

实施要点：
1. 页文先按编号条款切段，段内 `_sentences` + `_reattach_conditional_riders`；`_WHOLE_CLAUSE_EXEMPTION`（`不含本条|不适用本条|未要求驻场`）命中即整段排除进审计。
2. `_clip` 标点边界收尾；空白模板人数句不进 facts。
3. 豁免行打 `conditional_excluded` 标记，`_mountable_clauses` 排除（不删行）；远程/临时现场碎片权重归零并路由到服务模式语义节或「其他服务承诺」。
4. 定向测试含 6.2 多段条款回归与第五章 7×24 远程运维/5*8 外 2 小时到场/一般 2h/严重 24h 不误伤断言。

<a id="be-iss069-t03"></a>
## BE-ISS069-T03：蓝图/滚动记忆机器记号与指令回声泄漏封死

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS069-T03 |
| 状态 | ready |
| 输入 | 取证：render_memory_block 拼接 `巡检（1）`、_cross_text 示例句誊抄、_chapter_running_summary 表格行污染放大回路 |
| 目标 | prompt 与滚动记忆不再含可誊抄机器记号与元话术；清洗覆盖全部泄漏形态且不误删合法承诺 |
| 涉及路径 | `backend/bid-core/icg/domain/technical_blueprint.py`、`technical_section_prompt.py`、`technical_volume.py`、`export_sanitizer.py` |
| 验收 | AC-11～AC-15 |
| 依赖 | 无 |

实施要点：
1. `render_memory_block` 主题去重、自然语言化、去 `label（n）`；引导行去指令括号；`extract_section_memory` 首节概述不凭词频标记主题。
2. `_cross_text` 删示例句、owner 缺失省略从句不输出"主责章节"；SECTION_SYSTEM_V2 增交叉指引/不承诺式/凭记忆编条号禁令。
3. `_chapter_running_summary` 表格行判定前移 strip 前；跳过主题（n）记号/待补充/元说明行。
4. `_META_STRONG` 扩展（含`主责章节/按第N节确立的口径/不额外承诺/已在前文详述/不新增资源承诺/杜绝.{0,6}超额承诺`）；`_THEME_REF_NOISE` 主题词（n）后缀剥除（误伤不可控则收窄词表并锁测试）。

<a id="be-iss069-t04"></a>
## BE-ISS069-T04：矩阵历史做法根除与跨章一致性/条款号错配收口

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS069-T04 |
| 状态 | ready |
| 输入 | 取证：矩阵 response 全系"历史做法"编造对比+错贴污染；严重故障 30 分钟 vs 15 分钟并存；`招标文件2.7条`虚构、`7.2条`张冠李戴 |
| 目标 | 停自动填充严守 SSOT；跨节故障分级/人员流程数字冲突检出；条款号存在性+错配双管警示 |
| 涉及路径 | `backend/bid-core/icg/domain/technical_matrix.py`、`tender_orchestrator.py`、`technical_verifier.py` |
| 验收 | AC-16～AC-20 |
| 依赖 | 无 |

实施要点：
1. `fill_technical_responses` 停自动填充（pending+`awaiting_generation`）；偏离表生成后单向提炼；错贴相关性下限校验保留复用。
2. 故障分级（严重/重大/紧急/一般）×（响应/到场/修复）跨节互查含表格行；人员变更报备工作日、巡检频次互查；窗口收紧防假阳性。
3. `_check_clause_references` 双管：不存在→虚构警示；存在但语境相关性低且不在本节挂载集→错配警示；正确引用（6.5 健康巡检、8.1/8.2 保密语境）不误报。
4. 全部仅警示不阻断导出。
