为什么有这个文件：记录 BE-ISS082-T01 的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免承诺账本、标题净化与核验精准化改动缺少可追溯交付闭环。

# BE-ISS082-T01 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS082-T01 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-082](../../issues/ISSUE-082.md) |
| 实际修改 | 三笔提交：29957e3 账本提纯与机器键屏蔽；8fbe62e 伪标题降级与同级重排；cc22528 核验/蒸馏/拒收/合并态收口；封板提交修复 CI 契约 2 失败与 Review 4 Bug（无正文不投影契约、正式标题免重排、混合商技红线保留、split sources 补齐、跨分块拒收收紧） |
| 验收证据 | tests/backend/test_iss082_*.py 两组 21 例、受影响回归 0 failed、smoke/OpenAPI/治理检查；详见验证记录 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [BE-ISS082-T01](../code/BE-ISS082-T01.md) |
| 验证记录 | [ISSUE-082 验证记录](../testing/iss082-writing-focus-toc-clean-ledger-precision-2026-12-16.md) |

## 实际完成

1. `commitment_ledger.py`：sla/headcount/frequency 类目增加量化门槛门禁（`_QUANTIFIED`），普通功能/维护/培训/周期报告条款不再误归；`owner_chapter_id` 改落叶子任务 ID；原文留空量化指标（`不少于（）人` 等）标 `missing_evidence`。
2. `technical_section_prompt.py`：冻结承诺块以 `_commitment_label` 渲染人类中文标签（`[SLA-响应]`/`[硬红线]` 形态），机器哈希键不进 Prompt；`tech_route` 仅注入技术栈主责节；系统 Prompt 增加名词短语子标题与管道表格硬规范。
3. `industry_writing_guide.py`：`render_guide_block` 新增 `section_title`/`section_role` 参数，实操要求与交付物按节主题切片。
4. `text_humanizer.py` / `export_sanitizer.py`：确定性剥离泄露的机器键（`sla.*`/`redline.*`/`技术规范<hash>` 等），`【待人工补充：…】` 统一规范为 `[待人工补充：…]`。
5. `docx_markdown.py`：超 24 字、含句读标点或以冒号引导语收尾的伪标题降级正文并剥编号前缀；保留的多级编号子标题按父级连续重排；TOC 继承最终标题文本。
6. `technical_constraint_check.py`：`_l0_lines`/`_l1_lines` 统一过 `non_tech_category` 与残缺引导句过滤，技术 constraint_check 只审真技术红线。
7. `industry_profile.py`：`foreign_domain_terms` 先排除 generic_it 与本行业词，`工单`/`调度` 跨行业误报清零。
8. `technical_response_distill.py`：挂载技术行正文缺失时落 `pending_review` 而非空串。
9. `technical_clause_extract.py`：客观项拒收作用域同主题命中即拒，跨分块缺细则放行不得复活。
10. `parse_decisions.py`：`reconcile_merge_metadata` 在抽取后处理修复缺 `merged_ids` 的主条目与孤儿成员行，关闭实测 API 死锁。

## 边界

未修改冻结面文件、前端代码、OpenAPI 契约或 `technical_rag.py`；未使用真实客户/项目专名；未重启或重部署生产环境；未验证真实 RAGFlow、真实内网模型、生产 MySQL 或生产部署。建议 PM 暂不定 done，待 QA/PD/CI 复核。
