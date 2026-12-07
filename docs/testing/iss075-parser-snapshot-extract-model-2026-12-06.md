# ISSUE-075 验证记录：parser_config 快照与抽取模型

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-075](../../issues/ISSUE-075.md) |
| Task | [BE-ISS075-T01](../tasks/ISS075-PARSER-SNAPSHOT-EXTRACT-MODEL.md#be-iss075-t01) |
| 验证日期 | 2026-12-06 |
| 验证结论 | 本地回归通过；生产模型切换与合成 DOCX 速度改善已真机核验；真实大文件并发和元数据质量不得虚标完成 |

## 本地回归

```bash
python -m pytest tests/backend/test_kb_admin.py tests/backend/test_ragflow_client.py -q
```

结果：**42 passed, 1 skipped in 44.49s**。

覆盖点：设置变化后 pipeline extractor `llm_id` 更新；数据集 parser_config 中 extractor `llm_id` 同步更新且不包含 outputs；rc2 无批量 apply 接口时逐文档 PATCH，PATCH 中 parser_config 与数据集快照一致；新版批量接口存在时不重复逐文档 PATCH。

## 快照漂移生产证据

- pipeline 画布已经改为 qwen3:8b 后，第一次合成验证仍打到 qwen3.6:35b，13 chunks 用时约 245s，keywords/metadata 为空。
- 数据集 GET 证实 `parser_config` 以组件 id 为 key，是独立快照；文档上传会复制该快照。
- 手工修正 5 个数据集后，history 2 个已有文档通过 document-patch 更新，其余 4 库无文档。

## qwen3:8b 思考模式证据

同一小关键词抽取请求直连 `192.168.0.246:11434/v1/chat/completions`：

- qwen3:8b + max_tokens 512：约 14～17s，`finish_reason=length`，content 为空，reasoning 约 860 tokens；
- qwen3:8b + max_tokens 2048：约 37s 才出现 content；
- `/no_think` 前缀/后缀不能关闭 reasoning；
- `think:false` 被 OpenAI 兼容端点忽略；
- `reasoning_effort=none`：约 0.98s，content 非空、reasoning 为 0。

RAGFlow rc2 实际摄入日志显示 qwen3:8b 多 chunk 并发时全部 `timeout awaiting response headers`，keywords/remaining 阶段跳过，最终 chunks 无关键词/元数据。

## 非思考型模型基准

直连模型服务器、同一关键词提示词：

- `qwen3:30b-a3b-instruct-2507-q4_K_M` 首次冷加载约 20.16s；随后 10 路并发全部成功，单请求约 0.8～7.2s，总耗时 7.19s，10/10 content 非空、reasoning 为 0。
- `frob/qwen3.5-instruct:9b` 10 路并发总耗时 12.19s，但 content 前有空 `<think></think>` 包装，存在污染关键词/JSON 的风险。
- `qwen2.5:7b` 10 路并发总耗时 10.33s，10/10 非空。

用户据此选择 `qwen3:30b-a3b-instruct-2507-q4_K_M`。

## 生产配置核验

- ICG kb settings revision：4 → 5。
- 新值：`qwen3:30b-a3b-instruct-2507-q4_K_M@LLM@OpenAI-API-Compatible`。
- 5 个数据集 parser_config extractor 均回读为同一模型。
- history 2 个已有文档通过 document-patch 更新；materials/manuals/fault_cases/products 当时无文档。
- 未重建数据集，未改 embedding。

## 生产合成 DOCX 验证

第一次最小 DOCX 因 OOXML 包不完整，被 RAGFlow office_oxide 拒绝；该测试文件已删除。这证明测试夹具不能只用 ZIP 伪 DOCX，不能计入性能结论。

第二次使用结构完整的合成 DOCX（14 个章节段落）：

- 上传入口约 1.21s；
- 最终 COMPLETED；
- chunks：14；
- RAGFlow `process_duration=37.669756433s`；
- 端到端 wall：42.56s；
- 首 chunk keywords 非空；
- 首个返回 chunk 的 metadata 为空；
- 测试文档已删除。

第三次使用显式包含项目名称、投标日期、行业、项目类型的合成 DOCX：

- 最终 COMPLETED；
- chunks：1；
- RAGFlow `process_duration=10.328491995s`；
- keywords 12 个；
- metadata 仍为空；
- 测试文档已删除。

与 qwen3:8b 快照修正后的对照：13 chunks 用 244.3s，keywords/metadata 为空。速度改善约 6.5 倍，且关键词实际生成。

## 未覆盖与后续

1. 未实测真实 10MB 文件和 5～10 文件并发，不能声称该场景达标。
2. 两轮合成样本 metadata 均为空；不得声称元数据抽取完全正常。下一步应查 RAGFlow rc2 Extractor metadata 的实际写入字段/JSON 契约，必要时单独热修。
3. 已有历史文档必须重新解析才会补齐关键词/元数据。
4. 真实 10MB 文件和 5～10 文件并发未测。

## 代码修复生产发布核验（2026-12-06）

- 初次传输完整镜像因内网/VPN 中断失败；随后改用更小且可核验的远端补丁镜像方式，以 `icg-app:word-native` 为基座复制本次两个 runtime Python 文件。
- 容器内哈希核验：`knowledge_base.py` 为 `3d9254586813b6f4a17033815bf0fe24c7425391d219e575a6a5801ab1c42c00`，`ragflow_pipelines.py` 为 `a8fc3f452b00b641fb60804e6a572ed0e27f755889ff764c0fef19ff5dde2575`，与本地提交文件一致。
- `icg-app:d528ad0` image id：`sha256:def5abde87df82e0dbbf2d84219b7c061bc6c87870d56d7055adea995a1cbf71`。
- 切换后 `icg-app` 运行 `icg-app:d528ad0`，外部 `/health` 返回 200 且 `production/mysql/persistent=true/healthy=true`，前端 `/` 返回 200；容器内 `parser_config_from_dsl` 可导入。
- 回滚容器保留为 `icg-app-pre-d528ad0-20261206160147`。
- 临时补丁构建目录和中断传输留下的部分镜像包已清理；运行时未做数据库 schema 变更。


## FE-ISS075-T02 上传占位反馈验证

- `pnpm --dir frontend/web test`：800/800 passed。
- `pnpm --dir frontend/web build`：执行 TypeScript 类型检查与生产构建；首次发现 `mergeKbUploads` 泛型对 `Record<string, any>` 过窄，已修正后复跑。
- 生产已发布 `icg-app:210af01`；`/health` 通过，前端产物中核验包含“上传与预处理中”，回滚容器 `icg-app-pre-210af01-20261206163856` 保留。

## PR #68 封板回归：显式部署快照核验与分页上传占位（2026-12-07）

### parser_config 快照

显式“部署 / 升级四库”现在即使流程 ID 与画布 DSL 未变，也会核验远端数据集与存量文档的 parser_config 快照。发现旧快照、缺失/不匹配同步指纹或核验失败时执行一次数据集 + 文档层回填；只有 `update_dataset` 与 `apply_parser_config` 都成功后才写入 `parser_config_sync_fingerprint`。文档层 PATCH 失败不会标记完成。

### 上传占位分页

知识库文档表改为受控分页。用户在第 2 页及以后发起上传时，前端立即回到第 1 页并置顶显示“上传中”占位行；单元回归构造 25 条正式文档、切到第 2 页、模拟上传后断言占位行立即可见。

### 封板验证汇总

- `tests/backend/test_kb_admin.py + tests/backend/test_ragflow_client.py`：46 passed, 1 skipped。
- Word 原生解析/上传受影响回归：41 passed。
- `tests/backend/test_iss067_final_closure.py`：7 passed。
- `export_openapi.py --check`：通过，100% consistent。
- 前端 TypeScript 与生产构建：通过；完整前端测试 801 passed / 0 failed。

状态仍为 in-review；真实 10MB/5～10 文件吞吐和 metadata 空问题不因本封板修复而消失。

## PR #68 最终收口：重建失败不丢旧绑定（2026-12-07）

Devin Review 确认重建原先把本地旧绑定提前删除，随后新数据集创建成功但读取摄入流程失败时会留下孤儿新库，且管理员无法按原绑定重试。现已调整顺序：不再提前删除旧绑定；`ensure_dataset(force_new=True)` 只有在新数据集创建、流程读取/绑定与快照同步全部完成后才写本地索引。中途失败时旧绑定保持完整，并 best-effort 删除尚未启用的孤儿新数据集。故障注入回归覆盖“第二次流程读取超时 → 旧绑定仍在/孤儿清理 → 恢复后重试成功”。状态仍为 in-review。

## PR #68 孤儿清理精确化补丁（2026-12-07）

Devin Review 发现上一轮 best-effort 清理仍可能按列库差集或历史别名误删已有数据集。现已改为：`ensure_dataset` 在实际 `create_pipeline_dataset` 成功处通过 sink 精确记录本次 `created_dataset_id`；重建失败清理时只删除这个确切 ID，且必须与旧绑定不同。已彻底移除按 `list_datasets` 差集或 `dataset_lookup_names` 名称/别名推断删除对象的逻辑。新增故障注入覆盖：列库异常、流程读取在创建新库前失败、历史别名库 `alpha::icg-materials` 同时存在时， delete dataset 零调用且旧绑定与别名库均保留。状态仍为 in-review。
