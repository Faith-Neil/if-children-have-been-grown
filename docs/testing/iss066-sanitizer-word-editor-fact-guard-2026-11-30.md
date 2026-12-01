为什么有这个文件：记录 ISSUE-066 的本地验证方式、结果与未覆盖边界。

它解决什么问题：防止把离线单测、Mock 或构建通过误写成真实 30B 全卷重跑完成。

# ISSUE-066 验证记录（2026-11-30）

| 项目 | 结果 |
|---|---|
| 后端新增回归 | `tests/backend/test_iss066_sanitizer_and_fact_guard.py`：11 passed |
| 后端直接或受影响聚焦回归 | 235 passed / 0 failed（iss065/iss066、section stream、technical quality/RAG/constraint、export deviation/precision 等 21 个直接受影响文件） |
| OpenAPI | `python backend/bid-core/export_openapi.py --check`：100% consistent |
| 前端类型检查 | `pnpm --dir frontend/web exec tsc -b --noEmit`：通过 |
| 前端生产构建 | `pnpm --dir frontend/web build`：通过 |
| 前端全量单测 | `pnpm --dir frontend/web test`：771 passed / 0 failed |
| 编辑器映射 | paper-markdown + paper-offset-mapping 18/18 passed；既有 PR #60 映射 10/10 保持通过 |
| Git 空白检查 | `git diff --check`：通过 |
| 治理检查 | `node scripts/check-project-governance.cjs`：通过，959 份 Markdown、541 项任务、66 项 Issue |
| 本地服务 | 已通过 `C:/icg-ops/Restart-Icg8710.ps1` 安全重启；`healthy:true`、`persistent:true`、`repository:mysql` |

## 关键覆盖

- `---`、`### 一`、`#### 1.`、`【机制/要点名】` 和 `1.6 1.` 输入不再产生 `1.1 ---` / `1.2 ###`，正文无裸井号、水平线或模板占位标签。
- 6 行应急响应表导出后 `len(table.rows)=7`；2 行故障分级表导出后 `len(table.rows)=3`；单元格文本无跨行串联。
- 同一叶子节重复生成后旧交付闭环消失，新交付闭环只出现一次；截断续写模型整节重输时不再首尾拼接双份正文。
- 180天/3年/7年归一化为天后检出跨章冲突；事实表登记项目经理不误报，未登记高频姓名检出；疑似合同编号提示人工核验。
- 无关章节 products 产品简介在 `retrieve_for_section` 出口被抑制。
- 表格单元格中的 `2.5` / `3.5` 小数阈值不再被误判为有序列表编号；未满表头列宽的半行会继续合并后续列，满行闭合后独立步骤仍留在表外。
- 引用块内 `> 3.` 起始的有序列表保留起始编号，序列化往返与偏移映射不回退为 `1.`。
- 未挂载质量命中没有 `section_key` / `task_id` 时不可勾选重生成；复检反馈必须由服务端 fanout、section.done 与 volume.done 共同确认，跳过项不显示「查看新正文」。

## 未覆盖与诚实边界

本轮未使用真实 30B 模型重跑整卷，未用真实客户标书重新导出全量 Word；表格破损形态以用户给出的真实代表样本和合成变体覆盖。真实服务已重启并核验；未用真实 30B 重跑整卷仍是业务效果边界。
