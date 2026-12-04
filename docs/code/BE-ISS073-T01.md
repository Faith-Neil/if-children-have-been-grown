# BE-ISS073-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS073-T01 |
| 关联 Issue | [ISSUE-073](../../issues/ISSUE-073.md) |
| 交付说明 | [../delivery/BE-ISS073-T01.md](../delivery/BE-ISS073-T01.md) |
| 验证记录 | [../testing/iss073-ragflow-rc2-rebind-2026-12-04.md](../testing/iss073-ragflow-rc2-rebind-2026-12-04.md) |

## 修改范围

- `backend/bid-core/icg/infra/ragflow_client.py`
- `backend/bid-core/icg/domain/knowledge_base.py`
- `tests/backend/fake_ragflow_v1.py`
- `tests/backend/test_kb_admin.py`

## 实现说明

### 1. 客户端兼容策略

`RagflowRetrievalClient.apply_parser_config` 不再假设所有 RAGFlow 1.0 版本都存在批量 `POST /api/v1/datasets/{id}/documents/apply-parser-config` 路由。

新的顺序是：

1. 先分页读取数据集文档。
2. 数据集为空时直接返回成功结果 `mode=empty`，不调用批量接口。
3. 数据集有文档时，仍优先尝试新版批量接口，兼容未来升级版本。
4. 批量接口返回 HTTP 404 时，判定为当前 rc2 版本不支持该路由，回退为逐文档 `PATCH /api/v1/datasets/{dataset}/documents/{document}`。
5. 非 404 错误不做兼容吞掉，继续上浮，避免把认证、权限、服务异常伪装成成功。

### 2. 文档级 PATCH 参数

`update_document` 增加 `parse_type`、`pipeline_id`、`parser_id`、`parser_config` 可选字段。它们只在调用方显式传入时进入 PATCH body，不影响原有元数据、启停用和改名逻辑，也不会触发重新解析。

### 3. 数据集重绑定调用

`KnowledgeBaseService.ensure_dataset` 在重新绑定摄入流程后，显式把当前 `parse_type=2` 与 `pipeline_id` 传给 `apply_parser_config`。这样 rc2 回退路径能把文档级 `pipeline_id` 回写到新流程，而不是只更新数据集记录。

### 4. fake RAGFlow 行为

`fake_ragflow_v1` 默认模拟真实 `v1.0.0-rc2`：没有批量 `apply-parser-config` 路由，但支持单文档 PATCH 持久化 `pipeline_id` 等字段。测试可打开 `supports_apply_parser_config` 模拟未来版本，验证批量优先路径仍然保留。

## 设计边界

本修复不改变数据集命名空间、不改变知识库检索、不改变解析流程 DSL、不调整 DeepDOC/LLM 抽取性能参数。上传后的解析耗时仍由文件大小、版面解析、切块、LLM 抽取和嵌入模型共同决定。
