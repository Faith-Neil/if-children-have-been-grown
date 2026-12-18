为什么有这个文件：登记真实生产验收（四川农商生产运行标 fddaa03 实证）暴露的写作账本噪声、整句式标题、核验误报与合并态死锁共性缺陷。

它解决什么问题：避免承诺账本跨章噪音、机器键泄露进正文、伪标题污染目录、非技术废标误进技术核验、覆盖视图大片空白与合并孤儿条款永久 pending 继续破坏跨行业主链路。

# ISSUE-082：承诺账本提纯、整句标题根治与核验蒸馏精准化

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-082 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-16 |
| 最后更新日期 | 2026-12-16 |
| revision | writing-focus-toc-clean-ledger-precision-r1 |
| 关联 Task | [BE-ISS082-T01](../docs/tasks/ISS082-WRITING-FOCUS-TOC-CLEAN-LEDGER-PRECISION.md#be-iss082-t01) |
| 关联 PR | 待创建（本地验证完成后创建） |
| 本地验收 | 通过（详见验证记录） |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [BE-ISS082-T01](../docs/delivery/BE-ISS082-T01.md) |
| 代码 / 流程解释 | [BE-ISS082-T01](../docs/code/BE-ISS082-T01.md) |
| 验证记录 | [ISSUE-082 验证记录](../docs/testing/iss082-writing-focus-toc-clean-ledger-precision-2026-12-16.md) |

## 现象与证据（fddaa03 真实验收实证）

1. 承诺账本 158 条中含大量噪声：普通功能/维护/培训条款（如「数据备份与恢复检测」「提供运维技术培训」「每满3个月提交报告」）误归 `sla`/`headcount`；`owner_chapter_id` 全部堆在父级章 ID，每个生成节都拿到同一份噪音列表；招标原文留空待填人数未标 `missing_evidence`。
2. 行业写作指南把巡检+故障+备份+安全四件套整段塞进每一节 Prompt；非技术栈主责节反复拿到完整 `tech_route`；冻结承诺块把 `sla.response`/`technical_spec.<hash>`/`redline.<hash>` 机器键直接暴露给写作模型。
3. 导出 Word 存在整句式伪标题（超 20 字完整陈述句、以「如下：」收尾）污染 Heading 与 TOC，并出现同级跳号。
4. `constraint_check` 把程序/资格/信用类废标引导句与残缺引导句（如「3.1.2 投标人有以下情形之一的，应当否决其投标：」）计入技术 L0 判定；`工单`/`调度` 在 generic_it 与异行业词典重复收录仍触发跨行业误报。
5. 覆盖视图 153 行中 139 行 `response_type` 为空串；合并成员行 `merged_into` 存在但主条目缺 `merged_ids` 时，PATCH/split/merge/batch-confirm 四条正式 API 路全部堵死（实证 409 死锁），条款永久 pending、`parse/confirm` 永不通过。
6. 跨分块评分仲裁：某分块按 `objective_or_price_item` 明确拒收的客观人员/报价主题，另一分块缺细则上下文时可同主题放行复活。

## 最高设计红线

1. 100% 跨行业通用，严禁真实客户/项目专名、窄词表或固定样本姓名黑名单；测试使用 IT、医疗、工程/制造等合成场景。
2. 严守冻结面：不改 `knowledge_base.py`/`kb_admin.py`/`kb_preprocess.py`/`ragflow_client.py`/`ragflow_pipelines.py`/`technical_rag.py` 核心检索阶梯。
3. 保持前端与 OpenAPI 向后兼容；系统永不自动产出 `deviate`。
4. 逐文件暂存；Issue 与任务卡最高 `in-review`；不动 ISSUE-073～081 状态；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS082-T01](../docs/tasks/ISS082-WRITING-FOCUS-TOC-CLEAN-LEDGER-PRECISION.md#be-iss082-t01) | 三笔提交：账本提纯与机器键屏蔽、伪标题降级重排、核验/蒸馏/合并态收口 | `commitment_ledger.py`、`technical_section_prompt.py`、`industry_writing_guide.py`、`text_humanizer.py`、`export_sanitizer.py`、`docx_markdown.py`、`technical_constraint_check.py`、`industry_profile.py`、`technical_response_distill.py`、`technical_clause_extract.py`、`parse_decisions.py`、`tests/backend/test_iss082_*.py` | AC-01～AC-10 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | sla/headcount/frequency 仅收纳量化门槛条款，普通功能/培训不误归 | 通过；test_iss082_ledger_precision.py |
| AC-02 | `owner_chapter_id` 落叶子生成节，分区后各节只拿本节承诺 | 通过；同上 |
| AC-03 | 原文留空量化指标标 `missing_evidence`，单一人数/SLA 约束 | 通过；同上 |
| AC-04 | 行业指南按节主题切片；非技术栈主责节不注入完整 tech_route | 通过；同上 |
| AC-05 | Prompt 冻结承诺块零机器哈希键；humanizer/sanitizer 剥离泄露键并统一 `[待人工补充]` | 通过；同上 |
| AC-06 | 超 24 字/含句读标点/「如下：」伪标题降级正文；同级编号连续无跳号；TOC 无伪标题 | 通过；test_iss082_heading_cleanup.py（python-docx 端到端） |
| AC-07 | 程序/资格/残缺引导句不进技术 L0 缺失/冲突判定 | 通过；test_iss082_verify_and_distill.py |
| AC-08 | it_ops 及异行业项目正文含 `工单`/`调度` 时 `cross_domain_term` 告警数为 0 | 通过；同上 |
| AC-09 | 挂载技术行无正文时蒸馏 `pending_review`，覆盖视图无大片空值；仍不自动产出 `deviate` | 通过；同上 |
| AC-10 | 跨分块同主题客观项拒收优先；合并孤儿/缺 merged_ids 行自动修复不再死锁 | 通过；同上 |
