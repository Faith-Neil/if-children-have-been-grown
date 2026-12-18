为什么有这个文件：解释 BE-ISS083-T00 切节修复（S5）的实现要点与关键路径，供复核对照。

它解决什么问题：让复核者不用翻全量 diff 就能理解编号子标题截空缺陷的根因、`section_body_for` 薄封装设计与单轨收口范围。

# BE-ISS083-T00 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T00 |
| 关联 Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 分支 | `feat/iss-083-spec-landing-and-section-boundary-fix` |
| 设计真源 | [2026-12-18 ISSUE-083 架构与实施设计方案（定稿）](../superpowers/specs/2026-12-18-iss083-architecture-design.md) §2 S5、§6.4 |

## 根因

`technical_volume.section_body(content, number, title, markers=None)` 按行扫描切节：找到 `{number} {title}` 标题行后，向后遇到第一个"边界行"即截断。`markers` 为空时边界判断退化为正则 `^(\d+(?:\.\d+)*)\s+`——任何编号开头的行都算下一节。生成正文习惯在节首直接写 `1.1.1 巡检内容` 这类编号小标题，于是节正文第一行就被当成边界，整节切出 0 字。`outline_heading_markers(outline)` 把边界收紧为"已确认目录的真实标题行集合"，内嵌编号小标题不再是边界。`technical_verifier`/`technical_blueprint`/`technical_quality`/`technical_assistant` 切节时都已传 markers，只有蒸馏三处与目录重排保留处漏传。

## Commit 2 实现

### `technical_volume.py`：新增薄封装 `section_body_for`

- 签名 `section_body_for(content: str, outline: dict, heading: dict) -> str`：内部固定调用 `outline_heading_markers(outline)` 构造边界集，再委托 `section_body`；不改变切节语义，只消除"忘记传 markers"这一犯错空间。
- 放在 `section_body` 定义之后、`replace_section_body` 之前；纯新增，不改任何既有函数行为。

### `technical_response_distill.py`：三处统一切换

- `distill_response_types`（投影全书响应类型）、`refresh_distilled_types`（写卷收尾重算哈希与投影）、`coverage_response_type`（覆盖视图读口径）三处，原来 `section_body(content, number, title)` 无 markers 调用，统一改为 `section_body_for(content, outline, heading) if heading else ""`。
- 人工值优先（`row.response_type` 非空直接返回）、无正文不投影（空 body 不产出条目）的契约不变；修复后原本被截空的节能取到真实正文，投影按既有规则产出 `comply`/`pending_review`。

### `response_trace.py:103`：核查结论——已正确，不改生产代码

- 该处切节已在外层预先计算 `trace_markers = outline_heading_markers(workflow.get("technical_outline") or {})` 并逐行传入（注释标注为 Devin Review 终板修复2），不属于漏传；本卡仅新增追踪回归测试锁定该行为，避免回退。

### `technical_outline.py:491`：同类第四处修复（单轨清查发现）

- `replace_outline` 的"已生成正文保留"逻辑按 task_id/标题从旧正文提取节体迁移到新骨架，调用 `section_body` 时同样未传 markers——旧节以编号小标题开头时提取为空，迁移即静默丢正文（违反 AGENTS.md"目录调整严禁以空标题骨架覆盖已有正文"红线）。
- 修复为 `section_body_for(old_content, previous_outline, source)`：注意此处 markers 必须按**上一版目录**（`previous_outline`）构造，因为切的是旧正文；封装签名正好满足。
- 该处不在评审原稿点名的三处之内，属本卡执行 grep 单轨清查时发现的同一缺陷类，与设计文档 §2 S5"统一 `section_body(..., markers)`"的处置口径一致，随本卡一并收口并在交付中显式登记。

## 入口和调用顺序

1. 整卷生成/单节重写收尾 → `refresh_distilled_types(workflow, content)` → 逐任务 `section_body_for` 取节正文 → `section_body_hash` + `distill_response_types` 落盘。
2. 覆盖视图/矩阵读行 → `coverage_response_type(row, task, content, outline, workflow)` → 人工值优先 → 落盘投影（哈希一致）→ 现算兜底。
3. 目录重排/重挂 → `replace_outline` → 旧正文按 `section_body_for`（上一版目录边界）提取节体 → 注入新骨架对应标题行后。

## 数据与状态

- 只改读取路径的切节边界，不改任何存储结构、workflow 字段或持久化逻辑；`distilled_body_hash` 的值会因正文取全而变化（取空哈希 → 取实哈希），属预期修正——首次刷新后覆盖视图投影由空变为实际值（设计文档 §8.6 已登记该用户感知变化）。
- 内存与 MySQL 两种持久化路径均不受影响（无 schema 变化）。

## 关键判断与异常

- `heading` 为空（任务未挂叶子节）时仍返回空串，行为与修复前一致。
- `outline` 无 headings 时 `outline_heading_markers` 产出空 frozenset，`section_body` 退化为旧正则边界——该情形只出现在无确认目录的非法流程中，保持原语义不额外加门。
- 系统永不自动产出 `deviate` 的红线不变；人工列 `response_type` 语义不变。

## 验证与限制

- 验证记录：[ISSUE-083 验证记录](../testing/iss083-spec-landing-section-boundary-2026-12-18.md)。
- 全部为合成样本单元/组件级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL；未触碰 `.17`/`.19`。
- 历史项目已生成的覆盖空值不会自动回填，需该项目下次刷新蒸馏（整卷生成/单节重写/编辑保存）后自然修复；不批量迁移旧数据（设计文档 §7.3 读时补默认原则）。
