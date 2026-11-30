为什么有这个文件：登记 ISSUE-065 离线验证命令、结果与 PR #60 存量失败区分。

它解决什么问题：防止把存量 CI 失败误报成本轮新引入，也防止把离线单测夸大为 30B 整卷实跑。

# ISSUE-065 写作质量验证记录（2026-11-30）

| 项目 | 结果 |
|---|---|
| 新增测试 | `python -m pytest tests/backend/test_iss065_writing_quality_and_sanitizer.py -q`：16 passed（含 Devin Review 收尾回归） |
| 直接受影响聚焦 | `test_iss065... + test_tv_m0_t31_clause_cleaning + test_technical_quality + test_tv_m0_t28_export_deviation + test_docx_markdown + test_iss064_workflow_qc_rag_writing`：92 passed |
| 条款清洗回归 | `test_tv_m0_t31_clause_cleaning + test_technical_quality + test_iss065...`：43 passed |
| ISSUE-064 回归 | `test_iss064_workflow_qc_rag_writing.py`：15 passed |
| 大范围聚焦回归 | `test_iss064* + test_technical* + test_export*`：207 passed / 15 failed；15 个同名失败均存在于 PR #60 backend CI（82 failed / 1588 passed）日志，判定存量失败 |
| OpenAPI | `python backend/bid-core/export_openapi.py --check`：100% consistent |
| 前端类型 | `pnpm --dir frontend/web exec tsc -b --noEmit`：exit 0 |
| 前端构建 | `pnpm --dir frontend/web build`：成功，仅有 chunk size/configLoader warning |
| 前端单测 | `pnpm --dir frontend/web test`：761 passed / 0 failed |
| 治理 | `node scripts/check-project-governance.cjs`：治理检查通过 |
| 本地服务 | `GET http://127.0.0.1:8710/health`：`healthy:true`、`persistent:true`、`repository:mysql` |

## 对象级 DOCX 证据

破损样本含 `⎮` 表头分隔符与单元格内 `1.
2.
3.` 硬换行。清洗后导出真实 `.docx` 字节，`python-docx` 读取结果为 `len(doc.tables)==1`、3 行，数据单元格为 `1. 制定计划；组织培训；输出记录`，普通正文段落中无 `⎮` 或裸露 Markdown 竖线表格。

## Devin Review 收尾增补

- 断行表格按列边界合并，3 列 DOCX 对象级断言第 2 列 `定位根因；并恢复服务`、第 3 列 `2小时`。
- AI 自证套话按句/分句剥离，`每月交付巡检报告。` 完整保留。
- 引用去重保留 `-5℃` / `5℃` 数值符号与不同溯源标识。
- 人员表碎片只拦截独立表题/典型表头，完整义务与带分值评分条款保留技术清单。
- Volume Writing Ledger 在同步/流式提交路径持久化，并在单节重生成前按当前已提交正文实时重建。

## 限制

本轮按用户要求以单元测试、集成测试与离线真实破损形态回归为准，未等待 qwen3:30b 重跑整卷；未合并 PR；未触碰 `.audit/`。
