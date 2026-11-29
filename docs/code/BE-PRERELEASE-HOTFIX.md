# BE-PRERELEASE-HOTFIX 代码说明（ISSUE-063）

## 模块地图

| 文件 | 变化要点 |
| --- | --- |
| `backend/bid-core/icg/domain/domain.py` | `Principal.task_execution` 标记、`task_principal()` 转换、`_project` 会话存活豁免（仅任务身份）、`_effective_model_config` 继承链插入公司默认与章节写作路由兜底 |
| `backend/bid-core/icg/domain/parse_jobs.py` | 解析后台链路在入口鉴权后转换为任务执行身份 |
| `backend/bid-core/icg/domain/technical_volume_sessions.py` | 生成会话入口同样转换；`section.done` 触发独立短事务逐节落库 |
| `backend/bid-core/icg/domain/technical_volume.py` | 新增 `replace_section_body`：按编号标题精确行定位的原位拼接，找不到标题行时原样返回 |
| `backend/bid-core/icg/domain/generation_orchestrator.py` | 配合逐节落库的事件传递 |
| `backend/bid-core/icg/domain/tender_orchestrator.py` | 目录编排异常独立保护写回 `tree_model_failed` 与原因 |
| `backend/bid-core/icg/domain/technical_outline.py` | 工作区中间态自愈对账、规则草稿标题去重、`enforce_leaf_mounts` 落库归一 |
| `backend/bid-core/icg/domain/technical_digest_outline.py` | `_first_leaf_descendant` 父节点挂载下推、`_normalize_mounts` 标题回退保留原编号、`leaf_share_cap` 集中度分档、`_mount_batches` 分批挂载、提示词去省略号与 S-xx 示例 |
| `backend/bid-core/icg/domain/technical_clause_cleaning.py` | 残句信号收紧（`_DANGLING_ENUMERATION`/`_FORM_LABEL`/`_FOOTNOTE` + `_STRONG_ACTION` 守卫）、`merge_near_duplicates` 近重复合并、integrity/counterparty_duty/commitment 分流 |
| `backend/bid-core/icg/domain/technical_clause_extract.py` | `toc_noise_line` 目录页噪声过滤、`normalize_rejection_pair` 否定词归一防反正义颠倒 |
| `backend/bid-core/icg/domain/task_model_routes.py` + `icg/api/task_model_routes.py` | `default_model_config_id` 存储、校验、schema 与 OpenAPI 同步 |
| `frontend/web/src/project/ProjectSettingsPage.tsx` | 模型来源徽章与非管理员只读说明 |

## 关键设计

1. **任务执行身份不是特权身份**：只豁免「会话是否仍存活」一项；账号停用、项目删除、跨公司、被移出成员仍实时拦截（见 `test_task_principal_writeback_survives_session_expiry` 正反两向断言）。
2. **逐节落库与最终提交分工**：`section.done` 短事务保证已生成节不丢；`commit_volume` 仍负责全卷一致性。失败/取消节不回写，标题缺失时 splice 原样返回不拼错位置。
3. **父节点不兼叶子是结构不变量**：模型挂载下推（编排侧）+ `enforce_leaf_mounts`（落库侧）双层保证，`plan_validation` 对最终合并树重算。
4. **继承链单向**：项目显式绑定 → 对应任务路由 → 公司默认项目模型 → 章节写作路由首选 → 公司已存/平台兜底；展示与运行同一链路。
