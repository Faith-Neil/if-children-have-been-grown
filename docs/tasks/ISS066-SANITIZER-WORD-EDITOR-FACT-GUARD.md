为什么有这个文件：把 ISSUE-066 的导出清洗回归、事实防伪造红线与编辑台纸面升级拆成可验收任务卡。

它解决什么问题：避免后端导出/写作事实与前端编辑器体验混成一张大卡，导致无法逐项核对或未经签署就标 done。

# ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD：导出清洗、事实红线与 Word 纸面编辑

日期：2026-11-30。关联 [ISSUE-066](../../issues/ISSUE-066.md)。分支 `feat/iss-066-sanitizer-word-editor-and-fact-guard`；关联 [PR #62](https://github.com/Faith-Neil/if-children-have-been-grown/pull/62)（已创建未合并）。

三张卡开工时登记为 in-progress；实现、交付、验证完成后最高只能转 in-review。QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准未完成前，严禁标 done；ISSUE-066 严禁 closed。本轮只做确定性工程修复与离线/本地验证，不合并 PR，不触碰或提交 `.audit/`。

<a id="be-iss066-t01"></a>

## BE-ISS066-T01 · 编号污染、断表合并与同节双份拼接根治

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-066](../../issues/ISSUE-066.md) |
| 依赖 | PR #61 已合入 main（merge commit `7895b89c5d8eda0bc7a6c5bd7f1751f6b6533c2f`） |
| PRD / 架构出处 | 主路径「分节生成 → 编辑锁定 → 检查拦截 → 两卷导出」；导出前确定性净化门禁 |
| 完成时交付 | [docs/delivery/BE-ISS066-T01.md](../delivery/BE-ISS066-T01.md) |
| 代码解释 | [docs/code/BE-ISS066-T01.md](../code/BE-ISS066-T01.md) |

范围：① 取消普通短行自动强加 `N.k` 编号的激进逻辑，严禁叶子节正文内出现 `1.1 ---`、`1.2 ###`、`1.3 【机制/要点名】`、`1.6 1. 用户反映...`；② 正文清洗删除所有独立 Markdown 水平分隔线行；③ 清除 Prompt 模板字面量与元标注；④ 叶子节内部 `### 一、xxx` / `#### 1. xxx` / `### 1. xxx` 不在行首拼 `N.k`，转为加粗独立行或合法低一级标题，正文和 Word 目录不出现裸 `###` / `####`；⑤ 仅对一级章内乱序数字子标题做同级纠偏，严格跳过有序列表、表格标题与交付闭环句；⑥ 修复多行表格续接：补齐表头列数或遇到新数据行边界立即截断，兼容省略行首/行尾 `|` 的数据行；⑦ 排查并保证逐节落库、单节重生成、整卷提交均为整节原位覆盖替换而非追加。

候选文件：`backend/bid-core/icg/domain/export_sanitizer.py`、`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/technical_volume_sessions.py`、`backend/bid-core/icg/infra/docx_markdown.py`、`tests/backend/test_iss066_sanitizer_and_fact_guard.py`。

可验证验收：

- [x] 含 `---`、`### 一、...`、`#### 1. ...`、`【机制/要点名】：...`、`1. 巡检范围` 的输入不产生 `1.1 ---` / `1.2 ###`，最终正文无裸 `###`、无 `---`、无占位标签。
- [x] 真实破损 6 行应急响应表与 2 行故障分级表清洗后行数列数 100% 还原。
- [x] 导出 `.docx` 经 `python-docx` 校验 `len(table.rows)` 与单元格文本准确无串行。
- [x] 生成一节 → 再次重生成/提交同一节，旧正文与旧交付闭环被完全替换，无双份正文拼接。

<a id="be-iss066-t02"></a>

## BE-ISS066-T02 · 全局事实最高基准、防伪造红线、materials 边界与质检增强

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-066](../../issues/ISSUE-066.md) |
| 依赖 | [BE-ISS066-T01](ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t01) 可并行；PR #61 的 Prompt/Ledger 基线 |
| PRD / 架构出处 | 全局事实表唯一正确链路；不编造与依据可追溯底线；多租户知识库隔离 |
| 完成时交付 | [docs/delivery/BE-ISS066-T02.md](../delivery/BE-ISS066-T02.md) |
| 代码解释 | [docs/code/BE-ISS066-T02.md](../code/BE-ISS066-T02.md) |

范围：① 清理 Prompt 中诱发字面复写和 `---` 的写法，禁止模型输出水平分隔线、裸 `###`/`####` 与“主责叶子节输出/不重复前章”等元话术；② 全局项目事实表作为最高事实基准，已登记项目名称、甲方、服务期、SLA、驻场/远程模式、项目经理、核心型号、总体技术路线必须 100% 沿用且质检不误报；③ 缺项禁编红线写入 System Prompt：未登记真实姓名写岗位角色或 `[待人工补充：项目负责人姓名]`；严禁编造历史合同名称/编号、验收份数、客户评价、过去日期故障案例、CVE；严禁编造未登记软硬件技术栈、版本号或认证；④ materials 工具型产品简介仅可作为我司自有后台运维支撑工具合理点题，不得夸大为向甲方现场部署整套大模型平台，不得编造简介未列版本号/功能模块；⑤ 对知识产权与保密、履约能力与信用、类似项目业绩、人员职责、服务周期与退场等无关章节降低或抑制通用产品简介强制注入；⑥ 质检增强日志留存跨章一致性、高频未登记人名与疑似伪造历史合同编号提示。

候选文件：`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/writing_knowledge_prompt.py`、`backend/bid-core/icg/domain/technical_rag.py`、`backend/bid-core/icg/domain/technical_quality.py`、`tests/backend/test_iss066_sanitizer_and_fact_guard.py`。

可验证验收：

- [x] Prompt 不再含字面 `- **【机制/要点名】**：` 示例，且包含禁止 `---`、裸井号标题、元话术、伪造人名/合同/案例/CVE/未登记技术栈的硬红线。
- [x] 全局事实表已登记的项目经理姓名不被假人名规则误报；未登记高频虚构姓名准确检出。
- [x] 日志留存 `180天 vs 3年 vs 7年` 跨章冲突被检出。
- [x] 业绩章节出现未见于资料库的合同编号模式时提示人工核验。
- [x] 知识产权/履约信用等无关章节不强制注入通用产品简介。

<a id="fe-iss066-t03"></a>

## FE-ISS066-T03 · PaperEditor Word A4 纸张样式与富文本渲染升级

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 5 小时 |
| 关联 Issue | [ISSUE-066](../../issues/ISSUE-066.md) |
| 依赖 | PR #60 的 `pmPositionToMarkdownOffset` 映射、选区边界、写作助手替换预览与撤销基线 |
| PRD / 架构出处 | 编辑台主路径；所见即所得单向数据真相源 |
| 完成时交付 | [docs/delivery/FE-ISS066-T03.md](../delivery/FE-ISS066-T03.md) |
| 代码解释 | [docs/code/FE-ISS066-T03.md](../code/FE-ISS066-T03.md) |

范围：① 核查 `paper-markdown.ts` 解析与渲染，合法 `###`/`####`、`**加粗**`、无序/有序列表、标准 Markdown 表格全部渲染为 ProseMirror 富文本节点，不暴露裸 `#`、`**`、`---`、`|`；② 相邻同级有序列表项序号自然递增；③ 编辑区外层浅灰文档工作区底色 `#f3f4f6`，正文画布居中 A4 纸张卡片（`max-width: 820px`、纯白 `#ffffff`、柔和边框阴影、模拟 Word 页边距 `48px 56px`）；④ 中文标书层级：H1～H4 递减字号与权重、正文 15px / `line-height: 1.75` / `#1f2937`、表格 `1px solid #cbd5e1` + 表头 `#f1f5f9` + 单元格内边距自动换行、招标原文引用块左侧蓝条 + 极浅底色；⑤ 严禁破坏既有偏移映射、选区边界、写作助手替换预览与撤销。

候选文件：`frontend/web/src/editor/PaperEditor.tsx`、`frontend/web/src/editor/paper-markdown.ts`、`frontend/web/src/shared/styles.css`、`frontend/web/tests/unit/paper-markdown.test.mjs`、`frontend/web/tests/unit/paper-offset-mapping.test.mjs`。

可验证验收：

- [x] 合法 Markdown 标题/加粗/列表/表格均成为富文本节点；正文区无裸 Markdown 符号。
- [x] 相邻有序列表序列化序号自然递增。
- [x] 纸张工作区与 A4 卡片样式符合指定色值、宽度、边距、字体层级、表格与引用块要求。
- [x] `paper-offset-mapping` 10/10 与全量前端单测 0 failed；`tsc -b --noEmit` 与生产构建通过。
