为什么有这个文件：登记知识库数据集在 RAGFlow `v1.0.0-rc2` 上重复提示“重新绑定摄入流程失败：RagflowHttpError”的兼容缺陷。

它解决什么问题：把真实接口证据、影响边界、修复验收和线上验证集中记录，避免把可兼容的 404 误判成数据集没有绑定，也避免用重建数据集掩盖客户端 API 版本差异。

# ISSUE-073：RAGFlow v1.0.0-rc2 摄入流程重绑定兼容

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-073 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-04 |
| 最后更新日期 | 2026-12-04 |
| revision | ragflow-rc2-rebind-r2 |
| 关联 Task | [BE-ISS073-T01](../docs/tasks/ISS073-RAGFLOW-RC2-REBIND.md#be-iss073-t01) |
| 关联 PR | [PR #68](https://github.com/Faith-Neil/if-children-have-been-grown/pull/68)（已创建，未合并） |
| 本地验收 | 通过：本地回归、真实 rc2 探针、生产发布验证 |
| 合入 | 未合入 |
| 发布 | 已热修发布 `icg-app:be24129`；随后被 ISSUE-074 的 `icg-app:word-native` 接替 |
| 交付说明 | [BE-ISS073-T01 交付](../docs/delivery/BE-ISS073-T01.md) |
| 代码 / 流程解释 | [BE-ISS073-T01 代码说明](../docs/code/BE-ISS073-T01.md) |
| 验证记录 | [iss073-ragflow-rc2-rebind-2026-12-04](../docs/testing/iss073-ragflow-rc2-rebind-2026-12-04.md) |

## 现象与证据

用户在公司 `co-997f5b1b` 知识库模块用 `rkadmin` 上传文档时反馈上传很慢，并持续看到此前部署时记录的警告：“数据集重新绑定摄入流程失败：RagflowHttpError”。

现场核验结果：

- RAGFlow 服务器版本为 `infiniflow/ragflow:v1.0.0-rc2`。
- 应用调用 `PUT /api/v1/datasets/{id}` 重新绑定 `pipeline_id` 返回成功。
- RAGFlow MySQL 元数据表 `knowledgebase` 中，5 个公司知识库数据集均已有正确 `pipeline_id`；上传中的文档记录也带有正确 `pipeline_id`。
- 因此“绑定本身失败”不是事实；真正失败的是随后调用的 `POST /api/v1/datasets/{id}/documents/apply-parser-config`，该路径在 `v1.0.0-rc2` 返回 HTTP 404。
- rc2 自带前端资源中不存在 `apply-parser-config` 路由；但其文档解析方式编辑逻辑会调用单文档 `PATCH /api/v1/datasets/{dataset_id}/documents/{document_id}`，并提交 `parse_type` / `pipeline_id` / `parser_config`。
- 当前上传文档处于解析中，进度约 21%，解析慢需要单独按 DeepDOC/嵌入模型耗时观察，不应与这个误导性绑定警告混为一谈。

## 影响与分流

- 影响范围：知识库管控端数据集 ensure/deploy/rebuild 后的 warning 记录、RAGFlow rc2 兼容、已有文档在流程更新后的解析配置回写。
- 不影响：多租户数据集命名空间、检索数据集选择逻辑、`kb_index` 主检索链路。
- 不纳入：RAGFlow 服务端升级；模型服务速度优化；DeepDOC 解析性能调优；手工 Dataset IDs 弹窗文案改造。
- 风险：如果简单忽略 404，已有文档在更换 pipeline 后可能仍保留旧文档级配置；因此必须在 rc2 上使用单文档 PATCH 兼容回写，而不是只吞掉错误。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS073-T01](../docs/tasks/ISS073-RAGFLOW-RC2-REBIND.md#be-iss073-t01) | 真实 rc2 404 证据与 pipeline_id 已落库证据；实现兼容回退并回归 | `backend/bid-core/icg/infra/ragflow_client.py`、`backend/bid-core/icg/domain/knowledge_base.py`、`tests/backend/` | AC-01～AC-05 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 明确记录 rc2 上 `apply-parser-config` 404、数据集 `pipeline_id` 已成功落库两类事实，避免误诊 | 通过：现场事实与临时数据集探针已写入验证记录 |
| AC-02 | 空数据集重绑定不再调用不存在的批量接口，也不再产生误导性 warning | 通过：新增 rc2 fake 回归，warning 为空且无批量接口调用 |
| AC-03 | 有历史文档且批量接口 404 时，客户端使用 rc2 支持的单文档 PATCH 回写 `parse_type/pipeline_id`；任一文档失败仍如实 warning | 通过：fake 回归验证 PATCH fallback；真实 rc2 探针确认 `pipeline_id` 落库；非 404 不吞错 |
| AC-04 | fake RAGFlow rc2 行为修正并有红绿回归；相关知识库测试通过 | 通过：42 passed/1 skipped，另相关知识库套件 20 passed/1 skipped |
| AC-05 | 部署到应用机后，5 个数据集重新 ensure/deploy 不再产生 `RagflowHttpError` warning，且上传文档解析链路真实核验 | 通过：生产 `icg-app:be24129` 上 5 个 warning 均为空；上传文档仍在解析中，未等待完成 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：不改变产品范围、角色或业务流程，只修复既有知识库能力在 rc2 的兼容缺陷 | `docs/PRD.md` 不改 | ragflow-rc2-rebind-r2 / ISSUE-073 / 2026-12-04 | 已核对 |
| ROADMAP | 无影响：不改变里程碑或发布顺序 | `docs/ROADMAP.md` 不改 | 同上 | 已核对 |
| ARCHITECTURE | 有影响但限于接口兼容事实：RAGFlow rc2 无批量 apply-parser-config，需单文档 PATCH 回退 | `docs/ARCHITECTURE.md` 或相关架构说明待核对 | 同上 | 待评估 |
| TASK_BOARD | 有影响：新增 BE-ISS073-T01 | `docs/TASK_BOARD.md` | 同上 | 已同步为 in-progress |
| PROJECT_STATUS | 有影响：记录 rc2 兼容热修进展 | `docs/PROJECT_STATUS.md` | 同上 | 已同步为 in-progress |
| DOCUMENT_INDEX | 有影响：登记 Issue、任务卡及后续交付/验证 | `docs/DOCUMENT_INDEX.md` | 同上 | 部分同步，交付/验证待补 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-04 | ragflow-rc2-rebind-r2 / in-review | 已通过真实 rc2 元数据库和前端资源定位：数据集 pipeline 绑定成功，批量 apply-parser-config 路由不存在导致误报；兼容补丁、本地回归、真实 rc2 单文档 PATCH 落库探针与生产发布验证完成，5 个数据集 warning 清零；解析性能另列限制 | SSH/RAGFlow MySQL/容器前端资源取证、pytest/OpenAPI、生产健康与 kb_index 核验，主 Agent |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-04 通过，含真实 rc2 探针与生产 warning 清零。
- 验证方式、通过及失败项、未覆盖范围：见验证记录。
- 六份基线同步与互链复核：已同步。
- PR 状态：[PR #68](https://github.com/Faith-Neil/if-children-have-been-grown/pull/68) 已创建，未合并。
- 合入提交与日期：未合入。
- 发布版本与日期：2026-12-04 `icg-app:be24129`；后续同机当前版本为 ISSUE-074 的 `icg-app:word-native`。

## PR #68 封板补充（2026-12-07）

PR #68 封板补充：显式部署在流程 ID/DSL 不变时仍核验并回填存量 parser_config；PATCH 失败不再误标同步完成。状态保持 in-review。
