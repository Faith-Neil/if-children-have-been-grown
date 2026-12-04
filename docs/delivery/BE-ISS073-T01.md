# BE-ISS073-T01 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS073-T01 |
| 状态建议 | in-progress；生产发布验证完成前不建议标 done |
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

本交付尚未包含生产新镜像发布后的最终验证；发布前不能把线上 warning 已消除写成事实。解析速度没有因为本补丁被声称改善：用户上传的约 19.7MB PDF 处于 DeepDOC/切块/LLM 抽取/嵌入链路，长耗时需要按性能专题单独评估。

## 基线与文档同步

- PRD：无影响，不改变产品范围、角色或业务流程。
- ROADMAP：无影响，不改变里程碑。
- ARCHITECTURE：有影响，补充 RAGFlow rc2 接口兼容事实。
- TASK_BOARD / PROJECT_STATUS / DOCUMENT_INDEX / Issue：已登记并同步，生产验证后再推进到 in-review。

建议 PM 在生产发布验证、QA/PD 复核完成后再决定是否标 done；当前不标 done。
