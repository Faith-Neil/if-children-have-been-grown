# BE-ISS075-T01 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS075-T01 |
| 状态建议 | in-review；建议 PM 复核后标 done |
| 关联 Issue | [ISSUE-075](../../issues/ISSUE-075.md) |
| 代码说明 | [../code/BE-ISS075-T01.md](../code/BE-ISS075-T01.md) |
| 验证记录 | [../testing/iss075-parser-snapshot-extract-model-2026-12-06.md](../testing/iss075-parser-snapshot-extract-model-2026-12-06.md) |

## 实际完成

- 修复 ICG 部署/升级知识库 pipeline 时的 parser_config 快照漂移：现在重绑定会显式回写数据集和已有文档快照。
- 本地回归：`test_kb_admin.py + test_ragflow_client.py` 合计 **42 passed, 1 skipped**。
- 生产知识库摄入抽取模型已按用户决定切换为 `qwen3:30b-a3b-instruct-2507-q4_K_M@LLM@OpenAI-API-Compatible`。
- 没有重建数据集，没有更换 embedding，没有改正文生成模型，没有使用公网模型。
- 5 个数据集的 dataset parser_config 均已核验为该模型；history 现有 2 个文档通过 rc2 单文档 PATCH 路径同步，其余 4 库当时无文档。
- 生产合成 Word 验证：14 个 chunks，RAGFlow `process_duration=37.67s`，端到端 wall 42.56s；对照 qwen3:8b 快照验证为 244s 且抽取结果为空。
- 验证文档均已删除。

## 重要发现

qwen3:8b 并非“模型太小所以慢”，而是在 Ollama OpenAI 兼容 `/v1/chat/completions` 中默认输出 reasoning：小关键词请求在 512 token 下约 14～17 秒且 content 为空，2048 token 约 37 秒才有正文。RAGFlow 10 个 chunk 并发时全部 60 秒超时。`reasoning_effort=none` 可让同样请求约 0.98 秒返回，但 rc2 不会注入该参数；因此选择非思考型 instruct 模型是更简单、少运维部件的方案。

## 限制与风险

1. 真实 10MB 文件和 5～10 文件并发尚未实测；37.67s 是小型合成 DOCX，不可外推为所有文件达标。
2. 两轮合成样本 keywords 非空，但 chunk metadata 均为空；不能声称元数据抽取质量已达标。该问题需要另查 RAGFlow Extractor metadata 写入/读取契约或模型 JSON 输出。
3. 已有历史文档需要重新解析才会用新模型补齐关键词/元数据；仅改配置不会改旧 chunks。
4. qwen3:30b-a3b-instruct 占用显存高于 7B/8B 小模型；但它为 MoE instruct，实测并发延迟显著低。后续若与正文生成模型争显存，需要按真实负载再评估。
5. 代码修复已提交 `d528ad0` 并已于 2026-12-06 发布到生产：`icg-app` 当前运行 `icg-app:d528ad0`（image id `sha256:def5abde87df82e0dbbf2d84219b7c061bc6c87870d56d7055adea995a1cbf71`）。为避开大镜像传输中的 VPN 中断，本次在远端以 `icg-app:word-native` 为基座、复制两个 runtime Python 文件构建补丁镜像；容器内两个文件 SHA-256 与本地提交逐一核验一致。旧容器保留为 `icg-app-pre-d528ad0-20261206160147`，外部 `/health` 与 `/` 均为 200。

## 文档同步

PRD/ROADMAP 无影响；ARCHITECTURE、TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX 与 Issue 已同步。建议 PM 在真实文件复测与代码发布核验后决定是否标 done。

## PR #68 封板补充

显式“部署 / 升级四库”不再因流程 ID 与 DSL 未变而跳过存量 parser_config 快照核验；远端数据集/文档旧快照会回填同步，同步失败不会写入成功指纹。任务仍保持 in-review。

## PR #68 最终收口补充

修复重建中途读取摄入流程失败导致旧绑定丢失的问题；失败时旧绑定保留、孤儿新库 best-effort 清理、恢复后可重试。任务仍保持 in-review。

## PR #68 孤儿清理精确化补充

已消除 best-effort 清理误删已有同名/历史别名数据集的风险；只有本次确切创建且尚未启用的新数据集 ID 会被清理。任务仍保持 in-review。
