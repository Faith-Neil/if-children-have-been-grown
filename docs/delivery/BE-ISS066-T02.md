为什么有这个文件：记录 BE-ISS066-T02 的实际修改、验收证据与未完成边界。

它解决什么问题：防止把确定性工程修复误写成已完成业务验收，并保留 QA/PD/PM 复核入口。

# BE-ISS066-T02：全局事实最高基准、防伪造红线、materials 边界与质检增强

| 字段 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前严禁 done。 |
| Issue | [ISSUE-066](../../issues/ISSUE-066.md) |
| 任务卡 | [BE-ISS066-T02](../tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t02) |
| 代码说明 | [BE-ISS066-T02 代码说明](../code/BE-ISS066-T02.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS066-T02 |
| 代码解释 | [BE-ISS066-T02 代码说明](../code/BE-ISS066-T02.md) |
| 验收 | 2026-11-30：tests/backend/test_iss066_sanitizer_and_fact_guard.py 7 passed，覆盖事实表登记项目经理不误报、未登记高频姓名检出、180天/3年/7年冲突、合同编号人工核验提示及 products 简介在无关章节被抑制注入；直接或受影响后端聚焦回归 190 passed。 |
| 项目进度 | ISSUE-066 实现完成并建议进入 review；建议 PM 标 done 之前仍必须完成 QA/PD/主 Agent/人类 PM 签署。 |
<!-- task-delivery:end -->

## 实际修改

- 修改范围：technical_volume.py、writing_knowledge_prompt.py、technical_rag.py、technical_quality.py、tests/backend/test_iss066_sanitizer_and_fact_guard.py。
- 实际内容：删除 Prompt 字面机制占位示例，补禁止水平分隔线、裸井号标题和元话术；把全局项目事实表写成最高事实基准并补人名、合同编号、案例日期、CVE、未登记技术栈禁编红线；materials 导语限定工具型产品简介仅作我司后台运维支撑工具点题；知识产权/履约信用/类似业绩/人员职责/服务周期与退场章节抑制通用产品简介注入；质检新增日志留存天/月/年归一化跨章冲突、高频未登记人名和疑似伪造合同编号/历史案例日期提示。
- 未做事项：已创建 [PR #62](https://github.com/Faith-Neil/if-children-have-been-grown/pull/62)，未合并；未触碰或提交 `.audit/`；未提交工作区未跟踪文件 `nul` / `probe_state.json`；未把离线单测或 Mock 结果写成真实 30B 全卷重跑。

## 验证与限制

tests/backend/test_iss066_sanitizer_and_fact_guard.py 7 passed，覆盖事实表登记项目经理不误报、未登记高频姓名检出、180天/3年/7年冲突、合同编号人工核验提示及 products 简介在无关章节被抑制注入；直接或受影响后端聚焦回归 190 passed。

限制：本轮是确定性清洗、Prompt/RAG/质检规则与编辑器呈现修复；未重新生成真实项目全卷，真实 30B 模型表现仍需用户在真机样本上复核。

## 三件套与索引同步

已同步 TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX、issues/index 与任务卡。PRD/ROADMAP/ARCHITECTURE 无结构性变化：本轮在既有分节生成、质检、导出与编辑台链路内修复缺陷，不改产品流程、里程碑或架构边界。
