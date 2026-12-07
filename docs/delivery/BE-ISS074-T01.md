# BE-ISS074-T01 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS074-T01 |
| 状态建议 | in-review；建议 PM 复核后标 done |
| 关联 Issue | [ISSUE-074](../../issues/ISSUE-074.md) |
| 代码说明 | [../code/BE-ISS074-T01.md](../code/BE-ISS074-T01.md) |
| 验证记录 | [../testing/iss074-native-word-fastparse-2026-12-04.md](../testing/iss074-native-word-fastparse-2026-12-04.md) |

## 实际完成

已按用户拍板热修历史标书 Word 上传链路：`.doc/.docx` 不再先经 LibreOffice 转成 PDF，也不再默认进入 DeepDOC 版面分析；现在链路为：

```text
原始 Word → 历史标书脱敏/预处理 → 原生 Word 上传 RAGFlow → ICG pipeline
```

同时完成：

- 新上传与数据集重建/搬库路径一致，Word 原件按原生后缀和 MIME 上传。
- `.docx` 继续执行 OOXML 包结构与资源预算校验，损坏或超预算文件仍以 422 拒绝；`.doc` 继续执行魔数校验。
- 历史标书脱敏/预处理保留在上传前，未被绕过。
- RAGFlow VM 已运行 3 个 `ragflow_server --ingestor` 进程；每个进程 1 个 worker，因此最多 3 个摄入任务并行，5～10 个文件会排队消费，而不是 10 个全部同时解析。
- 用户授权删除的旧 PDF 解析文档 `6df92752a80f49b8835dc1041a3b118e` 已终止并清理；RAGFlow 容器重启后数据库中无该 document / ingestion_task / task 记录。
- 应用机 192.168.35.17 已切换到 `icg-app:word-native`（源提交 `ada6bc7`），健康检查与前端入口通过。

## 验收证据

- 定向后端回归：`test_kb_admin.py`、`test_iss067_session_lock_docx_degrade.py`、`test_tv_m0_t24_four_datasets_preprocess.py`、`test_iss059_review_hotfix.py` 合计 **37 passed**。
- OpenAPI 契约检查通过，无接口漂移。
- 生产容器内可见 ISSUE-074 代码；`/health` 返回 production/mysql/persistent=true/healthy=true；前端 `/` 返回 200。
- RAGFlow 容器内核实 3 个 ingestor 进程，重启后 CPU 空闲回落。
- 生产合成小 DOCX 上传链路实测：上传请求约 1.60s，RAGFlow 中文件名保持 `.docx`，MIME 为 DOCX；入库字节不含合成原始敏感串。RAGFlow pipeline 最终完成，1 个 chunk，`process_duration=112.42s`；验证文档在完成后已删除。
- 同版本脱敏预处理复算显示，合成采购人、项目编号与金额分别被替换为 `[某甲方]`、`[项目编号]`、`[合同金额]` 类占位符；该步骤发生在 RAGFlow 上传前。

详细命令、输出与限制见 [验证记录](../testing/iss074-native-word-fastparse-2026-12-04.md)。

## 限制与风险

1. **不能声称 10MB 文件已经完成性能验收。** 生产实测用的是约 1.4KB 的合成最小 DOCX。它证明原生链路、脱敏、pipeline 触发和并发配置生效，但不代表真实 10MB 文件的总耗时。
2. 小文件仍在 RAGFlow pipeline 内耗时 112.42s；这说明 DeepDOC 不再是瓶颈后，LLM 关键词/元数据抽取、标题切块、embedding 等后续组件仍可能主导总耗时。需要用户重新上传真实 Word 后按实际文件继续测量。
3. 3 个 ingestor 提高的是并行吞吐，不会把单个文件的所有阶段线性提速 3 倍。
4. 最终切换使用了当日早些时候的 MySQL/blob 备份和既有回滚容器；未在 `word-native` 切换前再生成一份独立数据库快照。此次热修无数据库 schema 变更且 blob 已宿主机持久化，但这一点如实记录为运维偏差。
5. RAGFlow rc2 删除“正在执行”的文档时，API 可能返回 success 但服务端日志提示任务执行中不能删除。本轮通过 stop/delete、重启与数据库复核完成清理；该删除语义另可作为后续健壮性改进，不在本卡内扩 scope。

## 基线与文档同步

- PRD：无影响，不改变产品范围、角色或知识库业务边界。
- ROADMAP：无影响，不改变里程碑。
- ARCHITECTURE：有影响，已补充 Word 原生快路径与 3 ingestor 运行边界。
- TASK_BOARD / PROJECT_STATUS / DOCUMENT_INDEX / Issue：已同步到 in-review。

建议 PM 复核生产证据、性能限制与用户重新上传真实文件后的表现后决定是否标 done；复核前保持 in-review。

## PR #68 封板补充

已封堵历史标书老式 `.doc` 未脱敏直接入库漏洞：无转换器时 422 Fail-Closed 且 RAGFlow 零调用；有转换器时先转 `.docx`，经统一 DOCX 安全校验和既有字节脱敏后才入库。重建迁移也恢复存量 DOCX corrupt/over_budget 预检，切换数据集前拒绝坏文件。任务仍保持 in-review。

## PR #68 最终收口补充

修复历史 `.doc` 成功上传后因入库字节已是 DOCX 而无法重建的问题；端到端重建回归通过。任务仍保持 in-review。
