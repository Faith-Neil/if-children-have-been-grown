# ISSUE-073 RAGFlow rc2 摄入流程重绑定兼容验证记录（2026-12-04）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-073](../../issues/ISSUE-073.md) |
| Task | [BE-ISS073-T01](../tasks/ISS073-RAGFLOW-RC2-REBIND.md#be-iss073-t01) |
| 验证日期 | 2026-12-04 |
| 验证结论 | 本地回归、真实 rc2 契约探针与生产发布验证通过 |

## 现场事实核验

1. RAGFlow 服务镜像为 `infiniflow/ragflow:v1.0.0-rc2`。
2. 应用调用 `POST /api/v1/datasets/{id}/documents/apply-parser-config` 返回 HTTP 404。
3. RAGFlow MySQL `knowledgebase` 表存在 `pipeline_id` 字段，5 个公司知识库数据集均已写入正确流程 ID；因此原 warning 是误导性误报，不代表数据集绑定失败。
4. 用户上传中的历史标书文档 `6df92752a80f49b8835dc1041a3b118e` 已携带正确 `pipeline_id` 并处于解析中。
5. rc2 前端资源不包含批量 `apply-parser-config` 路由；其单文档解析方式编辑使用 `PATCH /datasets/{dataset}/documents/{document}`。

## 真实 rc2 契约探针

使用临时数据集和临时小文本文件验证，未触碰用户正在解析的文档；探针结束后临时数据集已删除。

- 创建临时数据集：HTTP 200，`code=0`。
- 上传临时文档：HTTP 200，`code=0`。
- 单文档 PATCH 提交 `parse_type=2` 与目标 `pipeline_id`：HTTP 200，`code=0`。
- RAGFlow MySQL `document` 表复核：临时文档的 `pipeline_id` 已持久化为 `1532a8ebe9104fdfa4377a69e300207d`。
- 清理临时数据集：HTTP 200。

## 本地自动化验证

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/backend/test_kb_admin.py tests/backend/test_ragflow_client.py -q` | 42 passed, 1 skipped |
| `python -m pytest tests/backend/test_knowledge_base.py tests/backend/test_kb_company_dataset_isolation.py tests/backend/test_tv_m0_t24_four_datasets_preprocess.py -q` | 20 passed, 1 skipped |
| `python export_openapi.py --check`（在 `backend/bid-core` 下执行） | OpenAPI contract 100% consistent |

新增回归覆盖：

1. rc2 空数据集重绑定不调用不存在的批量接口，warning 为空。
2. rc2 有历史文档时只尝试一次批量接口，404 后回退单文档 PATCH，并提交 `parse_type=2` 与当前 `pipeline_id`。
3. 若未来版本支持批量接口，仍优先走批量接口，不额外 PATCH 文档。

## 已知非本轮失败

同仓 legacy `tests/backend/test_ragflow_kb_sync.py` 在整组运行时有 5 个失败，失败点是旧测试使用公司管理员调用现已要求平台管理员的配置读取路径，以及一个 409 建库冲突；这些路径不经过本次修改的 `apply_parser_config` 兼容逻辑。本次直接相关的知识库管控、RAGFlow 客户端、公司隔离与四类数据集预处理测试均通过。

## 生产发布验证

- 镜像：`icg-app:be24129`，压缩包 SHA-256 `fef24c388e11105bf6b80084d6083951d02f4f3db91a60aa6617910544814712`，远端哈希一致后载入。
- 发布前备份：MySQL `/root/icg-backups/icg-pre-be24129-clean-20261204-090710.sql.gz`（398347 bytes，gzip 通过，stderr 为空）；blob `/root/icg-app/backups/icg-blobs-pre-be24129-20261204-090646.tar.gz`（444426 bytes，3 个文件）。
- 旧容器保留：`icg-app-pre-be24129-20261204092015`；新容器 ID `414bca156f4558db5293a04301a157f8951117c525bbaba0925e844feb63b458`。
- `/health` 返回 production/mysql/persistent=true/single_process=true/healthy=true；前端 `/` 返回 200；blob 挂载内仍见 3 个文件。
- 已在生产容器内重新 ensure `history/materials/manuals/fault_cases/products` 五个数据集：5 个 `warning` 均为空，`kb_index` warning 数为 0。
- 用户文档 `6df92752a80f49b8835dc1041a3b118e` 仍处于解析中；发布验证时进度约 27.8%，尚未产生 chunks。

## 未覆盖与限制
- 未执行完整业务验收：登录、建项、招标解析、矩阵、生成、编辑锁定、检查拦截、两卷导出均不属于本任务。
- 未调整解析性能。用户上传的约 19.7MB PDF 解析慢主要发生在 DeepDOC 版面解析、切块、LLM 抽取与嵌入阶段；绑定误报修复不等于解析提速。

## PR #68 封板回归：显式部署不再漏同步存量快照（2026-12-07）

针对 Devin Review 指出的“流程 ID 与画布 DSL 未变时跳过存量 parser_config 同步”缺陷，已补充回归：远端数据集和文档被人为改成旧模型快照、流程 ID 与 DSL 均保持不变后，调用 `/api/v1/kb-admin/pipelines/deploy` 仍会核验并回写数据集与文档快照。文档层 PATCH 失败时不得写入成功指纹，后续部署必须重试。

本轮自动化结果见 ISSUE-075 验证记录的封板汇总；本记录只登记与 ISSUE-073 rc2 兼容链路的交叉影响。状态仍为 in-review。
