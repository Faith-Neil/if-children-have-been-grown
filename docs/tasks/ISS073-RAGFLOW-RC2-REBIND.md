为什么有这个文件：把 ISSUE-073 的 RAGFlow rc2 兼容修复拆成可独立验收的后端任务卡。

它解决什么问题：明确修复边界是客户端 API 兼容与回归验证，而不是重建数据集或升级 RAGFlow。

# ISS073-RAGFLOW-RC2-REBIND：RAGFlow rc2 摄入流程重绑定兼容任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-073](../../issues/ISSUE-073.md) |
| 登记日期 | 2026-12-04 |
| 版本 | r1 |

<a id="be-iss073-t01"></a>
## BE-ISS073-T01：apply-parser-config 缺失时的 rc2 单文档回退

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS073-T01 |
| 状态 | in-progress |
| 输入 | 真实 RAGFlow `v1.0.0-rc2`：`POST /api/v1/datasets/{id}/documents/apply-parser-config` 返回 404；`knowledgebase.pipeline_id` 已正确落库；rc2 前端使用单文档 PATCH 写 `parse_type/pipeline_id/parser_config` |
| 目标 | 空数据集不误报；有文档时在批量接口缺失的 rc2 上逐文档回写解析配置；失败仍如实 warning；不改变租户隔离与检索语义 |
| 涉及路径 | `backend/bid-core/icg/infra/ragflow_client.py`、`backend/bid-core/icg/domain/knowledge_base.py`、`tests/backend/fake_ragflow_v1.py`、`tests/backend/test_kb_admin.py`、`tests/backend/test_ragflow_client.py` |
| 验收 | AC-01～AC-05 |
| 依赖 | 无 |

实施要点：
1. 修正 `apply_parser_config` 客户端语义：先检查数据集文档；空数据集直接成功返回，不调用批量接口。
2. 有文档时优先尝试新版批量 `apply-parser-config`；HTTP 404 时按 rc2 契约回退为逐文档 `PATCH /datasets/{dataset}/documents/{document}`。
3. `ensure_dataset` 调用时显式传入当前 `parse_type=2` 与 `pipeline_id`；不得把 404 直接包装成“重新绑定失败”。
4. fake RAGFlow 增加/修正 rc2 行为开关，默认反映真实 rc2：无批量接口但支持单文档 parser PATCH；补红绿回归。
5. 保持 secrets 不入日志、仓库或验证记录。
