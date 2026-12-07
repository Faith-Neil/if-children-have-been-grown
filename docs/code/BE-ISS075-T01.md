# BE-ISS075-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS075-T01 |
| 关联 Issue | [ISSUE-075](../../issues/ISSUE-075.md) |
| 主要路径 | `backend/bid-core/icg/domain/knowledge_base.py`、`backend/bid-core/icg/infra/ragflow_pipelines.py` |
| 变更提交 | `d528ad0` |

## 改了什么以及为什么

RAGFlow rc2 的 pipeline 画布、数据集 parser_config、文档 parser_config 是三份配置。数据集在绑定时复制 pipeline 参数，文档上传时再复制数据集参数。原实现重绑定 pipeline 时只写 `parse_type/pipeline_id`，没有显式回写快照；因此 pipeline 已换新模型，新上传文档仍会按旧数据集快照抽取。

新增 `parser_config_from_dsl`：从后端执行视角的 agent DSL components 提取每个组件的 `obj.params`，深拷贝并移除 `outputs` 声明，形成 RAGFlow 数据集/文档使用的组件级快照。

`ensure_dataset` 在 pipeline 变更或记录不一致时：

1. 读取当前 pipeline agent DSL；
2. 生成 parser_config 快照；
3. `update_dataset(... parse_type=2, pipeline_id=..., parser_config=...)` 显式回写数据集；
4. 继续调用既有 `apply_parser_config`，新版批量接口存在时批量应用，rc2 404 时按 ISSUE-073 的兼容逻辑逐文档 PATCH。

## 数据与状态

该修复不写 ICG 业务表结构，不改变数据集 ID，不重建向量。它只影响 RAGFlow 侧数据集/文档解析配置。已有文档要重新解析后才按新配置生成 chunks。

## 关键边界

- 不把 graph form 当作真相源；先读 agent 后端 DSL，因为 RAGFlow 执行以组件 params 为准。
- `outputs` 是画布/执行输出声明，不属于 rc2 parser_config 快照；真实数据集读取也显示 extractor 下无 outputs。
- 公网模型仍禁止；本任务只选择内网 Ollama 中已有模型。
- 模型切换是生产配置变更，不硬编码进代码；代码只保证以后切换时快照不再漂移。

## PR #68 封板补充：显式部署强制核验存量快照

`ensure_dataset(..., force_snapshot_sync=True)` 只由显式部署入口传入。它会计算当前画布 parser_config 快照指纹，核验远端数据集与分页文档快照；若指纹缺失/不匹配或远端仍为旧快照，则重新执行数据集回写和 `apply_parser_config`。只有两步都成功才保存 `parser_config_sync_fingerprint`；失败时清空该指纹并保留 warning，避免把半截同步误记为完成。

## PR #68 最终收口补充

重建不再先删除本地旧绑定。`ensure_dataset` 完成新数据集创建、流程读取/绑定与快照同步后才原子写入新绑定；若此前失败，重建路径 best-effort 删除未启用的新数据集，旧数据集和旧索引绑定保持可用。

## PR #68 孤儿清理精确化

`ensure_dataset(..., created_dataset_sink=...)` 只在真实创建新数据集成功后记录确切 ID。重建失败清理只使用该 ID，不再列库、不再比较名称、不再处理历史别名，因此列库失败或同名/别名库并存都不会造成误删。
