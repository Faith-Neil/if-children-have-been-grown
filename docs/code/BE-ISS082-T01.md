为什么有这个文件：解释 BE-ISS082-T01 三笔提交的实现要点与关键路径，供复核对照。

它解决什么问题：让复核者不用翻全量 diff 就能理解账本提纯、标题净化与核验蒸馏修复的根因与做法。

# BE-ISS082-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS082-T01 |
| 关联 Issue | [ISSUE-082](../../issues/ISSUE-082.md) |
| 分支 | `feat/iss-082-writing-focus-toc-clean-and-ledger-precision` |

## Commit 1（29957e3）账本提纯与机器键屏蔽

- `commitment_ledger.py`：新增 `_QUANTIFIED`/`_BLANK_QUANTITY`。`_classification` 对 sla/headcount/frequency 类目一律要求量化信号；`_owner_chapter` 优先返回 `task_id`（叶子节）；`_BLANK_QUANTITY` 命中且无人填值时直接 `missing_evidence`，不再受 `facts` 存在与否干扰。
- `technical_section_prompt.py`：`_COMMITMENT_KEY_LABELS` + `_commitment_label` 把 `sla.response`/`technical_spec.<sha>`/`redline.<sha>` 转成 `SLA-响应`/`技术要求`/`硬红线`；渲染行不再带原始键。`tech_route` 在非栈主责节（报告/沟通/人员/承诺/制度类标题且不含栈操作词）从注入的 fact_sheet 副本剔除。标题/表格硬规范进 `SECTION_SYSTEM_V2`（不占 user 预算）。
- `industry_writing_guide.py`：`_practice_topic_key` 取实操要求前缀主题，`_topic_matches` 按节标题/角色命中切片；未命中的节只保留术语风格。
- `text_humanizer.py`、`export_sanitizer.py`：`_MACHINE_KEY`/`_CN_PLACEHOLDER` 确定性安全网，分别接在 humanize 链与 `strip_internal_markers`。

## Commit 2（8fbe62e）伪标题降级与同级重排

- `docx_markdown.py`：`_append_heading_blocks` 收紧——>24 字、含 `。！？；;，,` 或以 `：:` 收尾的「标题」降级 para（`_demote_to_para` 剥编号前缀）；仅「编号+≤24字短前缀+正文」允许拆为标题+段。`_renumber_headings` 在 `blocks()` 收尾对多级编号按父级连续重排，`docx_style.py` 的 TOC 条目自然继承最终标题。

## Commit 3（cc22528）核验/蒸馏/拒收/合并态收口

- `technical_constraint_check.py`：`_tech_line_ok` 统一 `classify_constraint` kind=tech_hard + `non_tech_category` 为空 + 非残缺引导句（`_FRAGMENT_LEADIN`），`_l0_lines`/`_l1_lines` 共用。
- `industry_profile.py`：`foreign_domain_terms` 先构建 native 词集（generic_it ∪ 本行业），外来域词命中 native 即跳过。
- `technical_response_distill.py`：`effective_response_type` 在 task 存在且行为技术条款时，正文缺失/`待补` 回落 `pending_review`。
- `technical_clause_extract.py`：`_filter_model_rejected_objective` 改为同主题 `_same` 命中即拒（作用域本身即客观拒收记录）。
- `parse_decisions.py`：`reconcile_merge_metadata` 在 `after_extraction` 内执行：主条目缺 `merged_ids` 时补齐并对齐 `_attach` 终态（merged+rejected+pre_merge）；主条目不存在时还原 `pre_merge` 状态解除合并。
