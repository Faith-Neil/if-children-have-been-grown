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
4. 代码镜像 `icg-app:d528ad0` 已构建；生产容器切换与回滚信息在交付最终状态时补充。
