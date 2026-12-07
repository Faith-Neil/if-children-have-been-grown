# BE-ISS076-T02 代码说明

## 新增模块

### `backend/bid-core/icg/domain/technical_scope.py`
全系统唯一「可挂载条款」判定口径。`is_mount_candidate(row)` 综合：技术条款标记、未拒绝、未 merged_into（由目标行代表）、非商务/资格 section_kind、非资格/废标条目类型、非废标约束角色、非残句、未被清洗分流排除、非商务语义条款。`mount_candidates(workflow)` 是目录校验/未挂载池/质量规则/uncovered 的共同分母；`linked_requirement_ids(headings)` 汇总目录节点全部挂载引用（requirement_id(s)/mount_ids/constraint_ids）。

### `backend/bid-core/icg/domain/outline_auto_mount.py`
确定性自动兜底挂载，零模型调用。`dice(left, right)` 字符 bigram Dice 相似度；`auto_mount_remaining(workflow, headings, tasks, cap_share=None)` 对未挂载残余条款打分：`total = .35*s_neighbor + .25*s_title + .25*s_theme + .15*s_src (+评分点同组 0.5)`，同分取叶子编号字典序最小（确定性可重现）。容量默认 `leaf_share_cap`；confirm 路径传 `cap_share=1.0` 强制挂载。阈值：≥0.12 normal，0<total<0.12 挂最优叶子标 low，=0 留池 `no_signal`。写回叶子 requirement_ids/mount_ids/score_refs/auto_mounted_ids、任务 requirement_ids/response_points（extracted_summary 1:1）、行 mount_origin=auto + auto_mount_confidence。**红线**：只在初始编目路径调用，replace_outline 严禁自动挂走 user_removed 项。

### `backend/bid-core/icg/domain/technical_response_distill.py`
response_type 派生口径。`effective_response_type(row, task, body)`：人工/矩阵非空值原样返回；无正文/待补返回 None；否则 `_content_response_detail` matched→comply、否则 pending_review，**永不自动 deviate**。`refresh_distilled_types` 在 write_volume 收尾以最新正文全量覆盖重写任务投影与 `distilled_body_hash`（陈旧投影不残留）；`coverage_response_type` 读时判定哈希一致性，不一致以最新正文现算不回写。

## 修改模块

- `technical_clause_cleaning.py`：新增 `_TOC_DOT_PAGE`/`_TOC_CHAPTERS`/`_NUMBER_UNIT`/`_TABLE_HEADER_WORDS` 与 `_table_header_fragment`；fragment_signals 增加 toc_line/table_header_fragment 信号、short_no_action 升级为 ≤5+无强动作+无数字单位+非★；「烟草行业」特判泛化为行业前缀可选。
- `technical_outline.py`：`_mountable_clauses` 委托统一口径；uncovered 精确差集；unassigned_pool 透出 pool_origin；replace_outline 删章退回/人工挂载标记；confirm_directory 重设计（user_removed 409 + 其余强制自动挂载，删除「其他服务承诺」倾倒）。
- `technical_response_plan.py`：validate_plan 委托统一口径；apply_response_plan 接线自动挂载；coverage_rows 的 response_type 走派生投影。
- `technical_digest_outline.py`：build_from_mounts 接线自动挂载（validate_plan 之前）。
- `technical_quality.py`：质量规则 1/7 委托统一口径。
- `technical_volume.py`：write_volume 收尾接线 refresh_distilled_types；_TOKEN_STOP/过渡句/评分表名公式去样本硬编码泛化。
- `workflow_schemas.py`：TechnicalHeading.auto_mounted_ids、UnassignedRequirementItem.pool_origin、CoverageRow.response_type 增 pending_review。

## 关键设计决策

1. confirm 路径在 user_removed 存在时跳过自动挂载直接 409：因 DomainError 会回滚写事务，先挂载再报错是无效功；安全门禁语义优先。
2. 容量满仍挂最优叶子（初编目宁挂载可微调，不制造强制手拖）；confirm 路径显式 cap_share=1.0。
3. 阈值 ≥0.12 经合成跨行业场景验证可分离语义相关/无关叶子；low 置信度条目仍挂载避免留池强制手拖，由前端标注供用户微调。
