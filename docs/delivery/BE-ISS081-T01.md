为什么有这个文件：记录 BE-ISS081-T01 的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免写作引擎、导出修复与去硬适配改动缺少可追溯交付闭环。

# BE-ISS081-T01 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS081-T01 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-081](../../issues/ISSUE-081.md) |
| 实际修改 | 三笔提交：84be766 写作 Prompt 接线；b7bcdff Word 导出清理；2d65eee 通用核验与覆盖收口 |
| 验收证据 | tests/backend/test_iss081_*.py 与 ISS076～080 定向回归、smoke、OpenAPI、治理检查；详见验证记录 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [BE-ISS081-T01](../code/BE-ISS081-T01.md) |
| 验证记录 | [ISSUE-081 验证记录](../testing/iss081-writing-engine-export-de-hardcode-2026-12-14.md) |

## 实际完成

1. `other_outline` 改从 `workflow["technical_outline"]["headings"]` 注入，保留旧 outline 回退；蓝图 `owned_commitments` 与 `referenced_commitments` 结构化进入 Prompt，并明确禁止自编未登记 SLA、人数、频次、质保期。
2. 系统 Prompt 区分结构性方案表与事实性私有证据占位符；子节编号按当前 `section_no` 动态下发，移除固定 `2.1.1` 示例。
3. Word 导出先解析加粗再清理单星；无编号章内一级标题降级为加粗正文；跨章编号子标题重编号；超长或正文粘连标题拆分/降级，不进入目录。
4. 假人名检测合并到 `personnel_name_guard.py` 单一结构形态源；空洞开场白泛化但保留标准、量化 SLA 与实质动作；`工单`、`调度` 纳入 `generic_it`；区间包含点值判定兼容。
5. `2小时内` 按上界处理，`30分钟至2小时` 两端独立单位统一换算；未解析区间仍不放行。

## 边界

未修改冻结面文件、前端代码、OpenAPI 契约或 `technical_rag.py` 检索阶梯；未使用真实客户/项目专名；未验证真实 RAGFlow、真实内网模型、生产 MySQL 或生产部署。建议 PM 暂不定 done，待 QA/PD/CI 复核。
