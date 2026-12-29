# AI-ISS084-RC5-T06 代码说明：RAG 数据状态与消费审计

- Issue：[ISSUE-084](../../issues/ISSUE-084.md)
- 交付：[交付记录](../delivery/AI-ISS084-RC5-T06.md)
- 验证：[离线记录](../testing/iss084-rc5-field-verification.md)

## 调用顺序及职责
本地登记数量不代表远端库实际状态；区分本地未同步、配置错误、超时/404/权限/零召回/过滤空，报错不传反射敏感信息。多产品共同节在已验证项目产品内分配候选和预算，记录 dataset/doc/source/chunk/消费；保留历史快照兼容和硬隔离。Schema/OpenAPI/TS 同步。

## 实际变更入口
- `backend/bid-core/icg/domain/technical_rag.py`
- `backend/bid-core/icg/domain/technical_rag_consume.py`
- `backend/bid-core/icg/domain/redline_board.py`
- `backend/bid-core/icg/domain/workflow_schemas.py`
- `frontend/web/src/project/coverage-quality-core.ts`
- `frontend/web/src/shared/types.ts`
- `spec/openapi/demo-v1.json`

## 验证与限制
检索初始定向 65 项通过、契约/新状态 22 项通过、最终预算和适用性定向 42 项通过；OpenAPI check 通过阶段记录。
无 .19 只读现场权限或原始证据，实际远端数量/解析状态/超时404根因未知；不能宣称真实选库已修好。
