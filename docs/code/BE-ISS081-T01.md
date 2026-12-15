为什么有这个文件：说明 BE-ISS081-T01 涉及代码路径、设计取舍与兼容性。

它解决什么问题：帮助复核者理解写作 Prompt、导出净化、质量核验与覆盖判定改动的真实实现边界。

# BE-ISS081-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS081-T01 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-081](../../issues/ISSUE-081.md) |

## 实现说明

- `icg/domain/technical_section_prompt.py`：真实 headings 注入其他章节归属；冻结承诺账本作为优先级 1 块注入；结构性方案表/事实占位符边界与动态编号进入系统/用户 Prompt。
- `icg/infra/docx_markdown.py`：先拆 `**bold**` 再清 leftover 单星，数字乘号保留；章内无编号一级标题降级；超长标题不渲染为 Heading。
- `icg/domain/export_sanitizer.py`：带点号的跨章子标题按当前章号改写前缀。
- `icg/domain/personnel_name_guard.py`：共享的人员语境姓名形态检测，不维护固定样本名单；`technical_verifier.py` 与 `technical_quality.py` 均复用。
- `text_humanizer.py`：空洞开场白从字面单例泛化为主语 + 空泛承诺动词形态，实质内容保护不变。
- `metric_slots.py`：区间完整包含点值时判定兼容；`industry_lexicon.json` 增加通用 IT 词 `工单`、`调度`。
- `technical_constraint_coverage.py`：尾部 `内` 识别为上界；独立单位范围端点统一换算；`超过 v 未动作` 的废标表述按允许上界建模。

兼容边界：不删顶层投影键，不改前端交互与 OpenAPI，不触碰冻结面和检索阶梯。
