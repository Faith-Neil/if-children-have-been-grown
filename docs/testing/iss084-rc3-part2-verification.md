# ISSUE-084 rc3 Part 2 验证记录

- 状态：in-review；基线：`origin/main @ 4dc4086`（PR #89 合入后）。
- 分支：`fix/iss-084-rc3-generation-and-gate`。本次不合并、不部署、不启用 auto-merge。
- 设计依据：[ISSUE-084 架构设计](../superpowers/specs/2026-12-21-iss084-architecture-design.md)、[ISSUE-084](../../issues/ISSUE-084.md)、[Part 1](iss084-rc3-part1-verification.md)。

## 四笔提交及实现

| 提交 | 变更与约束 |
|---|---|
| 1（Part 1 评审残余） | `technical_clause_extract.py` 显式卷别和 OCR 按列角色/重复结构归属评分；`technical_clause_cleaning.py` 区分硬换行边界与 PDF 软折行，数字末尾参与截断补全。 |
| 2（A3） | `technical_rag_consume.py` 同产品候选优先；`technical_section_prompt.py` 消除加粗冲突、保留评分锚点和冻结账本硬约束、显式记录预裁剪及全局裁剪；`commitment_ledger.py` 与 `technical_volume.py` 区分招标要求和已确认自有证据，生成时未证实资质/履约数值留待人工；`scope_rules.py` 区分外部合同承诺和工程参考参数。 |
| 3（A4） | `technical_response_distill.py`、`technical_volume.py` 与 `deviation_renderer.py` 精准匹配本标正文并保留人工状态、冻结事实及对应节引用；无有效匹配不补造正文；`technical_deviation_llm.py` 约束兜底证据及缓存。 |
| 4（A6 + B） | `scoring_table.py`、`scoring_mirror_outline.py` 子项短语专属归属；`technical_volume.py` 与 `redline_board.py` 首段/标题/顶置表核验及编号承诺函；`metric_slots.py` 与 `evidence_gate.py` 来源列、时长动作、覆盖窗口、动作范围、未知等级及原句诊断；`export_service.py` 内审稿回执真实 blocker；`check_orchestrator.py` 归并矩阵问题并保留明细；前端锁定深链接加载并复用技术单卷形式组。 |

## 定向验证

- Commit 1：独立定向 262 passed；恢复后 24 passed。
- Commit 2：独立定向 175 passed；企业能力来源补强 38 passed。
- Commit 3：恢复后定向 201 passed。
- Commit 4：后端 102 passed；前端恢复后完成 835 项单测、类型检查与生产构建。
- 各定向批次存在交集，不累加为总测试数。

## 集成门禁

首轮完整指定后端回归 829 passed / 3 failed：停用词兼容入口、完整通用招标 SLA 来源句的等级、质保期与质保的业务对象识别。修复后，未放宽核心词交集或真实越权承诺门禁，所有原失败用例与新增反例均通过。

| 检查 | 实跑结果 |
|---|---|
| `python -m pytest -q tests/backend/test_iss084_*.py tests/backend/test_iss083_*.py tests/backend/test_iss076_*.py tests/backend/test_iss078_*.py tests/backend/test_iss079_*.py tests/backend/test_iss080_*.py tests/backend/test_iss069_review_fixes.py tests/backend/test_iss077_extract_resilience.py tests/backend/test_technical_only.py tests/backend/test_technical_tender_ground.py` | **834 passed / 0 failed，exit 0**（85.74 秒，1 条依赖弃用警告） |
| `pnpm --dir frontend/web lint` | exit 0 |
| `pnpm --dir frontend/web test` | **835 passed / 0 failed，exit 0** |
| `pnpm --dir frontend/web build` | exit 0（打包体积警告） |
| `python backend/bid-core/smoke_t06.py` | exit 0，合成 HTTP 业务路径及导出验证；真实模型未调用 |
| `python backend/bid-core/export_openapi.py --check` | exit 0，契约一致 |
| `node scripts/check-project-governance.cjs` | exit 0，1099 份 Markdown、582 项任务、84 项 Issue |
| `node --test tests/governance/*.test.cjs` | 12 passed / 0 failed |
| `git diff --check` / 基线差异空白检查 | exit 0 |
| 文件红线 | `workflow_orchestrator.py` 349 行不变；另两处保护文件不变；无 .audit 或未跟踪临时文件入库 |

以上为规定离线门禁，不是完整仓库 CI 的最终结论。

## 基线与交付同步

| 对象 | 同步结论 |
|---|---|
| PRD / ROADMAP | 原需求和发布顺序不变，修补既有质量门禁，不改业务原文。 |
| ARCHITECTURE | 继续现有 SSOT，不新增迁移、外部服务或接口。 |
| Issue / TASK_BOARD / PROJECT_STATUS | 已同步 rc3 补充修复和验证链接；ISSUE-083/084 与原任务状态保持 in-review。 |
| DOCUMENT_INDEX / delivery / code | D-1319 登记本验证记录，相关 T01～T05 原交付及代码说明增加补充链接，不改历史证据。 |

## 真实环境边界

未触碰两台内网机器；未连接真实模型或 RAGFlow、未执行生产 MySQL 验收、真实四样本及 Word 动态页码验收留待后续。在云端开发机 Chromium 程序缺失、浏览器下载被拒的情况下，浏览器运行时补充测试未执行；此次以前端单测、类型检查、生产构建提供离线证据。合成测试不等于生产可用；不建议 PM 标 done。
