为什么有这个文件：记录 ISSUE-084 PR-0（契约冻结、共享锚点底座与治理预注册）的真实验证命令、结果、覆盖范围与局限。

它解决什么问题：防止把局部单测或静态通过误写成全链路通过，并让复核者能重跑同一批门禁。

# ISSUE-084 PR-0 验证记录（2026-12-21）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务 | [CONTRACT-ISS084-T00](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#contract-iss084-t00) |
| 分支 | `feat/iss-084-pr0-contracts-and-stubs` |
| 基线 | `origin/main @ af121f8`（PR #80 合入后；mergeCommit `4501d26` 与 af121f8 diff 为空已核实） |
| 验证日期 | 2026-12-21 |
| 结论 | 本地工程门禁全部通过；最高 in-review，不代表已合入或已发布 |

## 验证环境

- 本机 Windows 工作区；后端 Python；前端 pnpm/TypeScript。
- 全部为合成数据纯函数单元测试与静态契约/治理检查；未连接真实 RAGFlow、真实内网 Qwen 或生产 MySQL。
- 未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`。

## 实跑门禁汇总

| 门禁 | 实际命令/方式 | 真实结果 |
|---|---|---|
| 锚点底座定向单测 | `python -m pytest -q tests/backend/test_iss084_section_refs.py` | **20 passed / 0 failed**，约 0.4s |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py --check` | exit 0；契约与运行 FastAPI 应用 100% 一致 |
| 前端类型门禁 | `pnpm --dir frontend/web lint`（`tsc -b --noEmit`） | exit 0 |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0 |
| 治理测试 | `node --test tests/governance/*.test.cjs` | 全数 pass |
| 补丁空白检查 | `git diff --check` | exit 0 |

> 以上六项门禁总耗时约 2 分钟，满足本地定向单轮 5 分钟内的拍板约束；全量后端回归（2300+ 例）按分工交 GitHub CI。

## 新增测试套件明细（`tests/backend/test_iss084_section_refs.py`，20 例）

| 分组 | 用例 | 锁定行为 |
|---|---|---|
| TestFormatSectionRef（1 例） | 锚点格式 | `format_section_ref` 产出 `[[ref:task_id]]` |
| TestResolveSectionRefs（9 例） | 正常解析 / 重排动态更新 / 删节回退 / 量词折叠 / 多锚点 / 空文本 / 无目录 / docx 透传 / 零泄漏 | 有效 task_id 替换为实时 number；目录重排后同一 task_id 解析为新章号；删节回退"相关章节"且审计 `dangling_anchor`；`第 第`/`节 节` 折叠；`for_docx_hyperlink=True` 原样透传；输出永不残留 `[[ref:` |
| TestScanInternalSectionRefs（10 例） | 有效引用 / 缺失断链 / 招标文件豁免 / 合同豁免 / 标准豁免 / 混合场景 / 空内容 / 无引用 / 三级节号 / 豁免窗口边界 | 有效节号不标断链；缺失节号标 `broken`；`招标文件/合同/GB 标准` 紧邻引用标 `exempt`；窗口边界（关键词距引用超过紧邻阈值或跨句）不豁免 |

## 开发期缺陷修复登记（单测驱动）

首轮实现按设计文档 §4.5 粗粒度"前视 20 字窗口命中白名单词即豁免"实现，`test_scan_multiple_refs_mixed` 即暴露跨引用豁免污染：`招标文件第 9.9 节另有规定。备用方案见第 8.8 节` 中，`8.8` 内部断链因窗口内的 `规定`/`招标文件` 被误豁免。修复为紧邻判定（间隔 ≤8 字且间隔段不含句末标点），修复后 20 例全绿。该细化已在交付文档风险节与 `section_refs.py` 头注释如实登记。

## 契约冻结面核查

| 核查项 | 结果 |
|---|---|
| `workflow_orchestrator.py` 行数 | 349 行零改动（未触碰） |
| `frozen_error_codes.py` / `infra/ragflow_client.py` | 未触碰 |
| Wave 1 独占文件（`scoring_table.py`/`technical_outline.py`/`redline_board.py`/`export_service.py` 等） | 未触碰 |
| OpenAPI diff 性质 | 只增不删：新增 FormColumnSpec/FormRequirement 模型与各可选字段，无既有字段/端点变更 |
| 数据库迁移 | 无（全部新字段读时补默认） |

## 覆盖范围与局限

- 覆盖：锚点解析/扫描纯函数全部分支、契约 schema 反序列化兼容（Pydantic 默认值）、OpenAPI 静态一致性、前端类型静态检查、治理索引一致性。
- 未覆盖：Word 原生超链接渲染（T03）、`required_phrases` 读时派生（T01/T04）、`outline_mode` 生成时写入与回退（T02）、端到端全链路（T05）——均属后续卡范围，本卡未提前实现。
- 未做真实招标文件、真实模型、生产 MySQL 验证；未重新部署。

## 治理复跑

提交前最终复跑：`node scripts/check-project-governance.cjs` exit 0（1086+ 份 Markdown、576+ 项任务、83+ 项 Issue，以实跑输出为准）；`node --test tests/governance/*.test.cjs` 全数 pass。
