为什么有这个文件：解释 CONTRACT-ISS084-T00 契约冻结与锚点底座的实现要点与关键路径，供复核对照。

它解决什么问题：让复核者不用翻全量 diff 就能理解新增契约字段的读时兼容设计、`[[ref:task_id]]` 锚点解析语义与外部文献豁免的紧邻判定根因。

# CONTRACT-ISS084-T00 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | CONTRACT-ISS084-T00 |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 分支 | `feat/iss-084-pr0-contracts-and-stubs` |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) §1.3、§2、§6、§7.1 |

## 契约冻结（`workflow_schemas.py` / `types.ts` / `demo-v1.json`）

### 新增类型与模型

- 四个 Literal 类型别名集中在 `OutlineHeadingInput` 之前定义：`RenderingGenre`（narrative/commitment_letter/deviation_table/structured_table）、`OutlineMode`（scoring_mirror/topic）、`FormGenre`（六类形式要求）、`ColumnSemanticRole`（八种表格列语义角色）。
- `FormColumnSpec`：表格列语义映射（raw_header + semantic_role + required），默认 `custom` 角色保证未知列安全留白。
- `FormRequirement`：形式要求完整 Schema，含 `template_id`/`genre`/`title`/`origin`/`target_volume`/`placement`/`columns`/`fill_rules`/`salutation`/`body_mandates`/`closing_phrase`（默认"特此承诺。"）/`signature_block`/`seal_rule`/`electronic_spec`/`linked_scoring_ids`/`source_ref`；除 `template_id`/`genre`/`source_ref` 外全部带默认值。

### 读时向后兼容设计（零数据库迁移的关键）

- `TechnicalOutline.outline_mode` 默认 `"topic"` 而非 `"scoring_mirror"`：存量已确认项目读时缺省即推断为主题模式，绝不强行重排覆盖用户已确认的旧目录；新项目走评分镜像由 T02 在生成时显式写入 `"scoring_mirror"`。
- `TechnicalHeading.rendering_genre` 默认 `"narrative"`：存量 heading 读时天然兼容。
- `OutlineHeadingInput` 五个新字段全部带默认值：旧前端 `saveDirectory` 不传这些字段时后端校验不报错；T02 的 `replace_outline` 继承逻辑负责防冲空（不在本卡范围）。
- `Workspace.form_requirements`/`form_compliance_checklist` 默认空列表：旧快照无此键时 Pydantic 反序列化零报错。
- 前端 `types.ts` 全部为可选字段（`?:`），旧数据零迁移；`DigestScoringItem` 补充 `part_name`/`parent_summary`/`sub_items`/`required_phrases`/`remarks_constraints`/`cross_references`/`evidence_format`/`grading_rubric` 可选透传字段（tender_digest 为 dict 透传，后端不建严格 ScoringRow 响应模型，避免对存量 digest 键的过度约束）。

## 锚点底座（`section_refs.py`）

### `format_section_ref(task_id)`

纯函数，返回 `[[ref:<task_id>]]`。纯 ASCII 标记，不与中文书名号、`{{fact:...}}` 变量或 `[标:...]` 引用冲突。

### `resolve_section_refs(text, outline, *, for_docx_hyperlink=False)`

1. 建立 `task_id -> heading` 实时索引（跳过空 task_id）。
2. 命中有效 task_id 且有 number 时替换为实时 `heading["number"]`——目录重排后 task_id 不变、number 变化，引用自动跟随，这是解决静态节号死链的核心。
3. task_id 被删节或编号缺失时安全替换为 `"相关章节"`（绝不在导出稿裸露 `[[ref:...]]`），并追加审计 `{"kind": "dangling_anchor", "task_id": ...}` 供 T04 红线台消费。
4. 量词折叠：替换后正则折叠 `第 第`、`节 节`、`第 X 节 节` 三类重复，保证 `"详见第 [[ref:t]] 节"` 渲染为 `"详见第 2.3 节"` 而非 `"详见第 2.3 节 节"`。
5. `for_docx_hyperlink=True` 时原样透传不替换：契约约定 docx 渲染层（T03 范围）负责把保留的标记转为指向 `_Sec_<task_id>` 书签的 Word 原生超链接；本卡只锁定透传行为。

### `scan_internal_section_refs(content, outline)`

- 匹配 `第 X.Y 节`（含三级 `X.Y.Z`）模式，逐条产出审计 `{kind, section_ref, position, context, valid, broken?, exempt?, exempt_prefix?}`。
- **豁免判定（与定稿 §4.5 粗粒度"前视 20 字"的有意细化，根因如下）**：开发期单测实证——若按"20 字窗口内命中白名单词即豁免"，散文噪声词会跨引用污染：如 `招标文件第 9.9 节另有规定。备用方案见第 8.8 节` 中，`8.8` 引用的 20 字窗口内既含 `招标文件` 也含 `规定`（`规定`本身就在白名单），导致真正的内部断链被误豁免。因此实现采用**紧邻判定**：白名单关键词末端与 `第` 之间间隔 ≤8 字且间隔段不含句末标点（`。！？；\n`）才豁免。真实外部引用形态（`招标文件第 X 节`/`合同第 X 节`/`GB 标准第 X 节`/`《XX法》第 X 节`）关键词与引用天然紧邻；散文噪声词与后续引用之间隔有句末标点或长距离，不触发豁免。
- 该函数是只读扫描器，供 T03 导出 QA 与 T04 红线台消费；产出 `broken=True` 的是疑似内部断链，`exempt=True` 的是外部文献引用（不计断链）。

## 词表数据（`tech_vocab.json`）

version 1→2，新增 `allowed_latin_abbreviations` 纯数据数组 90+ 项（覆盖 SLA/VPN/CMDB/RTO/RPO/ISO/ITSS/CMMI/CPU/RAM/IOPS/SQL/API/HTTP/TCP/IP/SSH/TLS/DNS/RAID/SAN/NAS/SOP/RACI/DBA/OS/VM/PDF/WPS/GB/TB/MB/ms/min/UPS/MTTR/MTBF/SNMP/IPMI 等通用缩写与度量单位）。品牌与产品名不进本文件（沿用 `product_family.json` 分工）；T03 导出 QA 孤立拉丁词检查四层白名单的第三层即消费本数组。

## 入口和调用顺序（T01～T04 消费契约）

1. T03 `cross_dedupe` 与 `deviation_renderer` 产出 `format_section_ref(task_id)` 锚点 → 导出前 `resolve_section_refs` 统一替换为实时章号 → `scan_internal_section_refs` 扫自由正文断链 → 审计进红线台。
2. T02 镜像大纲写入 `outline_mode`/`scoring_item_id`/`rendering_genre` → T05 前端读取展示与透传保存。
3. T01 形式提取产出 `FormRequirement` 列表 → `Workspace.form_requirements` 出参 → T02 蓝图按 `target_volume`/`placement` 调度体裁节。

## 数据与状态

- 只新增带默认值的契约字段与独立纯函数模块，不改任何既有函数行为、存储结构或持久化逻辑；内存与 MySQL 两种持久化路径均不受影响（无 schema 变化）。
- `section_refs.py` 无任何运行时依赖（仅 `re`/`typing`），不导入其他 domain 模块，保证 Wave 1 四分支可安全并发引用零循环依赖。

## 验证与限制

- 验证记录：[ISSUE-084 PR-0 验证记录](../testing/iss084-t00-verification.md)。
- 全部为合成样本单元级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL；未触碰 `.17`/`.19`。
- `for_docx_hyperlink` 的 Word 超链接渲染、`required_phrases` 派生回填与 `outline_mode` 生成时写入均属 T01～T03 范围，本卡未提前实现。
