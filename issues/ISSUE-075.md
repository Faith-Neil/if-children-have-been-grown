为什么有这个文件：登记 RAGFlow rc2 摄入参数快照漂移与思考型模型导致摄入超时的一组根治热修。

它解决什么问题：避免以后在 ICG 更换摄入抽取模型后，新上传文档仍按数据集/文档里的旧 parser_config 快照调用旧模型；同时记录 qwen3:8b 思考模式不可用于该链路的实测证据和用户改选非思考型 instruct 模型的决定。

# ISSUE-075：摄入参数快照漂移与抽取模型超时根治

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-075 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-06 |
| 最后更新日期 | 2026-12-06 |
| revision | parser-snapshot-extract-model-r2 |
| 关联 Task | [BE-ISS075-T01](../docs/tasks/ISS075-PARSER-SNAPSHOT-EXTRACT-MODEL.md#be-iss075-t01) |
| 关联 PR | [PR #68](https://github.com/Faith-Neil/if-children-have-been-grown/pull/68)（已创建，未合并） |
| 本地验收 | 通过：42 passed, 1 skipped；生产合成 DOCX 链路已真机核验 |
| 合入 | 未合入 |
| 发布 | 生产配置已热修正；代码修复已以 `icg-app:d528ad0` 发布，健康检查通过 |
| 交付说明 | [BE-ISS075-T01 交付](../docs/delivery/BE-ISS075-T01.md) |
| 代码 / 流程解释 | [BE-ISS075-T01 代码说明](../docs/code/BE-ISS075-T01.md) |
| 验证记录 | [iss075-parser-snapshot-extract-model-2026-12-06](../docs/testing/iss075-parser-snapshot-extract-model-2026-12-06.md) |

## 现象与证据

1. RAGFlow `v1.0.0-rc2` 会把 pipeline 组件执行参数复制到数据集 `parser_config`；文档上传时又复制数据集快照。只更新 pipeline 画布不会刷新已有数据集快照，导致新文档仍调用旧抽取模型。
2. 生产取证：pipeline 已是 `qwen3:8b` 时，新上传文档仍调用 `qwen3.6:35b`；手动修正 5 个数据集和历史文档快照后才切到 qwen3:8b。
3. qwen3:8b 在 Ollama OpenAI 兼容 `/v1/chat/completions` 中默认生成 reasoning。小关键词请求 512 token 下 14～17 秒且 content 为空；2048 token 约 37 秒才产出正文。RAGFlow 10 个 chunk 并发时全部 60 秒超时，关键词与元数据为空。
4. 同一服务上 `reasoning_effort=none` 后 qwen3:8b 单请求约 0.98 秒；但 RAGFlow rc2 不会注入该参数。用户因此改选无需代理的非思考型 `qwen3:30b-a3b-instruct-2507-q4_K_M`。
5. 非思考型 qwen3:30b instruct 直连实测：10 路并发关键词请求全部 0.8～7.2 秒完成，10/10 非空。

## 影响与分流

- 影响范围：知识库五类数据集的 pipeline 重绑定、已有文档 parser_config 回写、新上传文档实际抽取模型、摄入速度。
- 不影响：embedding 模型、数据集 ID、正文生成模型、招标文件 pipeline、公网模型红线、脱敏前置。
- 不纳入：公网模型、RAGFlow 二进制修改、Ollama 服务端模板改造、抽取字段数量裁剪。用户此前决定暂不降低关键词/元数据抽取强度。
- 已有文档不自动重新解析；需要按当前 pipeline 重跑解析才会补齐关键词/元数据。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS075-T01](../docs/tasks/ISS075-PARSER-SNAPSHOT-EXTRACT-MODEL.md#be-iss075-t01) | 修复快照漂移；按用户决定切到非思考型 instruct 模型并真机验证 | `backend/bid-core/icg/domain/knowledge_base.py`、`backend/bid-core/icg/infra/ragflow_pipelines.py`、RAGFlow/ICG 生产配置 | AC-01～AC-07 | in-review |

| [FE-ISS075-T02](../docs/tasks/ISS075-PARSER-SNAPSHOT-EXTRACT-MODEL.md#fe-iss075-t02) | 上传大文件时立即给出列表占位反馈，避免误以为上传失败 | `frontend/web/src/library/KnowledgeBaseAdminPage.tsx`、知识库纯逻辑 | 前端 800/800、生产构建、生产核验 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 复现并记录 rc2 parser_config 快照漂移机制 | 通过：生产 pipeline/数据集/文档三层取证已记录 |
| AC-02 | 重绑定 pipeline 时显式回写数据集与已有文档 parser_config | 通过：代码修复与 FakeRagflow 回归 |
| AC-03 | 证明 qwen3:8b 思考模式是该 OpenAI 兼容链路不可用原因 | 通过：单请求与并发证据、reasoning_effort 对照已记录 |
| AC-04 | 按用户决定切换 qwen3:30b-a3b-instruct 且不需要重建数据集 | 通过：生产设置 revision 5，5 个数据集快照核验一致 |
| AC-05 | 生产合成 DOCX 真实摄入完成且实际速度显著改善 | 通过：14 chunks，`process_duration=37.67s`，wall 42.56s；对照 qwen3:8b 244s 且抽取为空 |
| AC-06 | 测试文件清理，不污染生产知识库 | 通过：验证文档均已删除 |
| AC-07 | 如实记录元数据与真实大文件边界 | 通过：关键词已生成；两轮合成样本 metadata 均为空，真实大文件未测 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：不改变知识库业务范围，只修复既有摄入链路 | `docs/PRD.md` 不改 | parser-snapshot-extract-model-r2 / ISSUE-075 / 2026-12-06 | 已核对 |
| ROADMAP | 无影响：不改变里程碑 | `docs/ROADMAP.md` 不改 | 同上 | 已核对 |
| ARCHITECTURE | 有影响：补充 rc2 快照语义和非思考型摄入模型约束 | `docs/ARCHITECTURE.md` RAGFlow 章节 | 同上 | 已同步 |
| TASK_BOARD | 有影响：新增 BE-ISS075-T01 | `docs/TASK_BOARD.md` | 同上 | 已同步为 in-review |
| PROJECT_STATUS | 有影响：记录生产配置、验证和边界 | `docs/PROJECT_STATUS.md` | 同上 | 已同步 |
| DOCUMENT_INDEX | 有影响：登记 Issue、任务、交付、代码说明、验证记录 | `docs/DOCUMENT_INDEX.md` | 同上 | 已同步 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-06 | parser-snapshot-extract-model-r2 / in-review | 完成快照修复、生产模型改选、合成摄入验证与本地回归；等待 PM/QA 复核和真实大文件复测 | pytest、生产 RAGFlow/Ollama 证据，主 Agent |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-06，42 passed, 1 skipped。
- 验证方式、通过及失败项、未覆盖范围：见验证记录；真实 10MB/5～10 文件未压测。
- 六份基线同步与互链复核：已同步。
- PR 状态：[PR #68](https://github.com/Faith-Neil/if-children-have-been-grown/pull/68) 已创建，未合并。
- 合入提交与日期：未合入。
- 发布版本与日期：2026-12-06，生产配置已热修正；`icg-app` 已切换到 `icg-app:d528ad0`，外部健康检查与前端入口均为 200，回滚容器保留。

## PR #68 封板补充（2026-12-07）

PR #68 封板补充：显式部署强制核验 parser_config 快照，上传占位改受控分页保证第 2 页发起上传也立即可见。状态保持 in-review。

## PR #68 最终收口补充（2026-12-07）

PR #68 最终收口补充：重建中新流程读取失败不再提前丢旧绑定，孤儿新库 best-effort 清理，恢复后可重试。状态保持 in-review。

## PR #68 孤儿清理精确化（2026-12-07）

孤儿清理改为只删除本次确切创建的 `created_dataset_id`，不再按列库差集或名称/别名推断；状态保持 in-review。
