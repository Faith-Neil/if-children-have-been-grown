为什么有这个文件：把 ISSUE-075 的 parser_config 快照根治、摄入模型改选与真机验证收口成一张后端任务卡。

它解决什么问题：明确修的是 RAGFlow rc2 快照同步和模型可用性，不把真实大文件吞吐或元数据质量虚标为已完成。

# ISS075-PARSER-SNAPSHOT-EXTRACT-MODEL：摄入快照与抽取模型任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-075](../../issues/ISSUE-075.md) |
| 登记日期 | 2026-12-06 |
| 版本 | r1 |

<a id="be-iss075-t01"></a>
## BE-ISS075-T01：parser_config 快照同步与非思考型摄入模型热修

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS075-T01 |
| 状态 | in-review |
| 输入 | 生产取证：pipeline 已升级但新文档仍复制旧数据集快照；qwen3:8b 在 OpenAI 兼容链路强制 reasoning 并导致并发超时；用户改选 qwen3:30b-a3b-instruct |
| 目标 | 重绑定 pipeline 时同步数据集与已有文档 parser_config；生产五库使用非思考型 instruct 模型；用合成 Word 真实验证速度改善且不污染知识库 |
| 涉及路径 | `backend/bid-core/icg/domain/knowledge_base.py`、`backend/bid-core/icg/infra/ragflow_pipelines.py`、`backend/bid-core/icg/infra/ragflow_client.py`（既有 PATCH 回退）、`tests/backend/fake_ragflow_v1.py`、`tests/backend/test_kb_admin.py` |
| 验收 | AC-01～AC-07 |
| 依赖 | ISSUE-073 的 rc2 单文档 PATCH 回退；ISSUE-074 的原生 Word 快路径 |

实施要点：

1. 从已部署 agent DSL 生成组件级 parser_config 快照，去除 outputs 声明。
2. `ensure_dataset` 重绑定同一数据集时显式 `update_dataset(... parser_config=...)`，再通过既有批量/单文档 PATCH 兼容路径回写已有文档。
3. FakeRagflow 模拟 rc2 快照复制语义，回归覆盖数据集快照与文档 PATCH 内容。
4. 生产侧按用户决定改选 `qwen3:30b-a3b-instruct-2507-q4_K_M@LLM@OpenAI-API-Compatible`，不重建数据集、不换 embedding。
5. 真机合成 DOCX 完成后删除，诚实记录关键词、metadata、真实大文件未覆盖边界。

可验证验收：

- [x] 本地定向回归通过，覆盖数据集快照和文档 PATCH 内容。
- [x] 生产五库 parser_config 回读为 qwen3:30b-a3b-instruct。
- [x] 合成 Word 摄入完成且速度显著改善。
- [x] 测试文件删除，不污染生产知识库。
- [ ] 真实 10MB/5～10 文件吞吐复测（留给用户文件或后续性能任务）。


<a id="fe-iss075-t02"></a>
## FE-ISS075-T02：知识库上传中占位反馈

| 项目 | 内容 |
|---|---|
| Task ID | FE-ISS075-T02 |
| 状态 | in-review |
| 输入 | 用户实测重解析已出现元数据，但上传大文件期间列表没有新文件占位，只能看到按钮加载，无法判断是否已接收上传 |
| 目标 | 上传请求发出后立即在文档列表显示“上传中”占位行；完成后替换为真实文档；失败时移除并上报错误；多文件上传可分别占位 |
| 涉及路径 | `frontend/web/src/library/KnowledgeBaseAdminPage.tsx`、`frontend/web/src/library/kb-admin-core.ts`、`frontend/web/src/library/knowledge-base-core.ts` |
| 验收 | 前端 800/800 单测通过，`pnpm build` 类型检查与生产构建通过，生产页面核验 |

不改变后端同步上传契约，不绕过脱敏/预处理；占位行只反映浏览器已接收文件并正在执行“上传 → 预处理 → RAGFlow 建档”。
