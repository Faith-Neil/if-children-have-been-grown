# BE-ISS073-T01 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS073-T01 |
| 状态建议 | in-review；建议 PM 复核后标 done |
| 关联 Issue | [ISSUE-073](../../issues/ISSUE-073.md) |
| 代码说明 | [../code/BE-ISS073-T01.md](../code/BE-ISS073-T01.md) |
| 验证记录 | [../testing/iss073-ragflow-rc2-rebind-2026-12-04.md](../testing/iss073-ragflow-rc2-rebind-2026-12-04.md) |

## 实际完成

已修复 RAGFlow `v1.0.0-rc2` 上“数据集重新绑定摄入流程失败：RagflowHttpError”的误报来源。根因不是数据集没有绑定流程，而是应用调用了 rc2 不存在的批量 `apply-parser-config` 路由。

修复后：

- 空数据集重绑定不再调用不存在的批量接口。
- 有历史文档时仍优先兼容未来版本的批量接口。
- 批量接口 404 时，按真实 rc2 契约逐文档 PATCH 回写解析配置。
- 非 404 错误仍如实上浮，不静默吞掉。

## 验收证据

- 真实 rc2 单文档 PATCH 契约探针通过，临时文档的 `pipeline_id` 已在 RAGFlow MySQL 中核实持久化，临时数据集已清理。
- `test_kb_admin.py + test_ragflow_client.py`：42 passed, 1 skipped。
- 知识库相关套件：20 passed, 1 skipped。
- OpenAPI 契约检查通过，无接口漂移。

详细证据见 [验证记录](../testing/iss073-ragflow-rc2-rebind-2026-12-04.md)。

## 限制与风险

生产发布验证已完成：`icg-app:be24129` 在 192.168.35.17 运行，健康检查通过；5 个公司知识库数据集重新 ensure 后 `kb_index` warning 数为 0。解析速度没有因为本补丁被声称改善：用户上传的约 19.7MB PDF 仍处于 DeepDOC 版面解析阶段，长耗时需要按性能专题单独评估。

## 基线与文档同步

- PRD：无影响，不改变产品范围、角色或业务流程。
- ROADMAP：无影响，不改变里程碑。
- ARCHITECTURE：有影响，补充 RAGFlow rc2 接口兼容事实。
- TASK_BOARD / PROJECT_STATUS / DOCUMENT_INDEX / Issue：已登记并同步，生产验证后再推进到 in-review。

建议 PM 复核生产证据和限制后决定是否标 done；复核前保持 in-review。

## PR #68 封板补充

rc2 兼容回退链路已随显式部署快照核验一起回归：批量接口 404 时仍逐文档 PATCH；若文档层同步失败，不再误写快照同步完成标记。任务仍保持 in-review。
