为什么有这个文件：登记写作生成、Word 导出与全局去硬适配第二阶段共性缺陷，并跟踪架构收口。

它解决什么问题：避免写作 Prompt 断线、模型自编 SLA、占位符误用、Word 导出串号/星号残留，以及假人名与套话清理继续依赖单样本补丁。

# ISSUE-081：写作引擎、导出修复与全局去硬适配

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-081 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-14 |
| 最后更新日期 | 2026-12-14 |
| revision | writing-engine-export-de-hardcode-r1 |
| 关联 Task | [BE-ISS081-T01](../docs/tasks/ISS081-WRITING-ENGINE-EXPORT-DE-HARDCODE.md#be-iss081-t01) |
| 关联 PR | 待创建（本地验证完成后创建） |
| 本地验收 | 通过（详见验证记录） |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [BE-ISS081-T01](../docs/delivery/BE-ISS081-T01.md) |
| 代码 / 流程解释 | [BE-ISS081-T01](../docs/code/BE-ISS081-T01.md) |
| 验证记录 | [ISSUE-081 验证记录](../docs/testing/iss081-writing-engine-export-de-hardcode-2026-12-14.md) |

## 现象与证据

1. `other_outline` 未从真实 `workflow["technical_outline"]["headings"]` 注入，分节 Prompt 缺少全书归属与禁止重复约束；蓝图中的冻结承诺账本未结构化进入写作 Prompt，模型仍可能自编 SLA 分级与时限。
2. 结构性方案表与事实性私有证据占位符混同，可能导致该直接输出的 Markdown 表格被占位符替代，或缺失企业私有事实时编造姓名、业绩与证书。
3. 子节编号示例写死，跨章可能照抄 `2.1.x`；Word Markdown 加粗解析顺序、子标题串号校验与超长标题降级不足，造成星号残留、目录串号与正文进入 TOC。
4. 假人名检测与空洞开场白清理仍存在样本化/窄枚举风险；`工单`、`调度` 与区间包含点值的 SLA 比较存在确证误报；PR #73 遗留 `2小时内` 上界和混合单位时间范围两处高发覆盖缺陷需收口。

## 最高设计红线

1. 100% 跨行业通用，严禁真实客户/项目专名、窄词表或固定样本姓名黑名单；测试使用 IT、医疗、工程/制造等合成场景。
2. 严守冻结面，不修改知识库 API、RAGFlow 客户端/管道与 `technical_rag.py` 核心检索阶梯。
3. 保持前端与 OpenAPI 向后兼容，不删除既有顶层投影键，不改前端交互。
4. 逐文件暂存，严禁裸 `git add -A`、强推或自动合并；Issue 与任务卡最高 `in-review`，不改 ISSUE-073～080 状态。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS081-T01](../docs/tasks/ISS081-WRITING-ENGINE-EXPORT-DE-HARDCODE.md#be-iss081-t01) | 三笔提交完成写作引擎、导出与去硬适配收口 | `technical_section_prompt.py`、`technical_volume.py`、`docx_markdown.py`、`export_sanitizer.py`、`docx_style.py`、`technical_verifier.py`、`technical_quality.py`、`text_humanizer.py`、`industry_lexicon.json`、`metric_slots.py`、`technical_constraint_coverage.py`、`tests/backend/test_iss081_*.py` | AC-01～AC-12 | in-progress |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | `other_outline` 从真实 headings 注入，含归属与禁止重复约束 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-02 | `owned_commitments` / `referenced_commitments` 结构化进入写作 Prompt，并禁止自编未登记 SLA | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-03 | 结构性方案表必须直接输出 Markdown 表格；仅 missing_evidence 的私有事实允许规范占位符 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-04 | 子节编号按当前 `section_no` 动态生成，无写死 `2.1.1` | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-05 | `**加粗**` 先于单星 leftover 渲染，导出无字面星号残留且 `7*24` 不受影响 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-06 | 跨章子标题串号自动重编号或降级，TOC 无串号 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-07 | 超长/正文粘连标题降级或拆分，不污染目录 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-08 | 假人名检测合并为单一通用形态源，占位符与岗位泛称零误报 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-09 | 空洞开场白形态泛化且实质内容保护零误删 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-10 | `工单`、`调度` 纳入 generic_it；区间包含点值判定兼容 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-11 | `2小时内` / `30分钟内` 按上界处理，更短正偏离通过覆盖与蒸馏 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |
| AC-12 | 混合单位时间范围统一换算；全套测试与门禁通过并同步文档 | 通过；tests/backend/test_iss081_*.py 与受影响回归见验证记录 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响；不改变产品范围与主流程 | `docs/PRD.md` 无需变更 | writing-engine-export-de-hardcode-r1 / ISSUE-081 / 2026-12-14 | 已复核 |
| ROADMAP | 无影响；不改变阶段与优先级 | `docs/ROADMAP.md` 无需变更 | 同上 | 已复核 |
| ARCHITECTURE | 有影响；写作 Prompt、导出净化与质量核验数据流收口 | 实现细节见 `docs/code/BE-ISS081-T01.md` | 同上 | 已同步 |
| TASK_BOARD | 有影响；新增 BE-ISS081-T01 | `docs/TASK_BOARD.md` | 同上 | 已登记 |
| PROJECT_STATUS | 有影响；新增 ISSUE-081 进展 | `docs/PROJECT_STATUS.md` | 同上 | 已同步 |
| DOCUMENT_INDEX | 有影响；登记 Issue、任务书、交付、代码与验证文档 | `docs/DOCUMENT_INDEX.md` | 同上 | 已登记 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-14 | writing-engine-export-de-hardcode-r1 / in-review | 三笔实现提交已完成；本地回归与工程门禁通过；待创建 PR 与 CI 复核 | 验证记录 / Devin |

关闭只表示本地验收和同步已完成。本 Issue 最高只能推进到 in-review；done/closed 必须由 QA、PD、主 Agent 与人类 PM 按流程核准。
