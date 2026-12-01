为什么有这个文件：记录 BE-ISS067-T02 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯，状态最高 in-review，建议 PM 复核后标 done。

# BE-ISS067-T02 交付：知识库 DOCX 原生降级与转换探测增强

| 项目 | 内容 |
|---|---|
| 状态 | in-review（建议 PM 标 done 前待 QA/PD 验收） |
| 关联 Issue | [ISSUE-067](../../issues/ISSUE-067.md) |
| 任务卡 | [../tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md](../tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md) |
| 验证记录 | [../testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md](../testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md) |

## 实际修改（含 Review 收尾）

1. `office_pdf.py`：`ICG_SOFFICE_PATH` 优先探测；`valid_docx_package` 加固——条目数 ≤200、声明总量 ≤50MB、单成员 ≤20MB、压缩比 >100 熔断、流式累计真实解压字节（CWE-409），禁止 DTD/`<!ENTITY`（XXE/Billion Laughs），XML 必须可解析且根节点为 WordprocessingML `document`，绝不全量解压所有成员；`prepare_for_deepdoc`/`convert_office_to_pdf` 新增 `diag` 结构化诊断（`converter_missing`/`timeout`/`exit_failed`）。
2. `kb_admin.py`：上传降级分级 + 审计与索引写入结构化 `fallback_reason`；`_migration_upload` 降级时从原始 Word 文件名重建 `.docx` 文件名并强制 DOCX MIME，绝不沿用旧索引 `.pdf` 元数据；重建链路同一分级口径。

## 验收证据

- 降级成功+脱敏链完整、坏件 INVALID_DOCX、老式 doc 出路 422、转换器优先、soffice 探测：见验证记录 AC-04～AC-07。
- Review 收尾新增：Zip Bomb 拒绝、ZIP 完整但 XML 缺闭合标签 422 且 RAGFlow 零调用、XXE 拒绝、迁移文件名/MIME 纠正、审计 `fallback_reason`、脱敏真实内容替换断言（合成机构名消失、`[某甲方]` 占位符存在）。

## 基线同步结论

- PRD v1.8：无需更新——知识库导入约束与涉密红线未变，本次为健壮性与安全加固。
- ROADMAP：无影响。ARCHITECTURE：`deploy/Dockerfile` 已预装 `libreoffice-writer` + `fonts-noto-cjk`（既有），部署架构无变化。
- OpenAPI：上传响应新增 `conversion_notice` 字段为向后兼容增加，契约检查通过。

## 限制

- 单测/模拟环境验证（monkeypatch 模拟转换不可用）；三台内网服务器实测留待部署窗口按 deploy/README 核验命令执行。
- 本机无 LibreOffice，真实转换路径以单测替身验证。
