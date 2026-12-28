为什么有这个文件：记录 BE-ISS084-T03 的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免确定性偏离表、卷首评标索引、导出结构 QA 与原子落盘缺少可追溯交付闭环，防止并行实施偏离定稿设计或误把本地验证写成已合入发布。

# BE-ISS084-T03 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-T03 |
| 代码解释 | [BE-ISS084-T03](../code/BE-ISS084-T03.md) |
| 验收 | 本地极速门禁核心 pytest 76 例全绿，封板补充导出兼容回归 38 例全绿；`smoke_t06.py`、OpenAPI 零漂移、治理检查、治理测试与 `git diff --check` 均通过；详见[验证记录](../testing/iss084-t03-verification.md) |
| 项目进度 | PR-3 本地实现与验证完成，最高 in-review；未合入、未发布；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T03 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务卡 | [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t03) |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |
| 代码解释 | [BE-ISS084-T03](../code/BE-ISS084-T03.md) |
| 验证记录 | [ISSUE-084 T03 验证记录](../testing/iss084-t03-verification.md) |

## 关联与状态

- 日期：2026-12-22；里程碑：ISSUE-084 三段管线升级 Wave 1 / PR-3。
- 分支：`feat/iss-084-pr3-deviation-index-and-export-qa`；基线：`origin/main @ f12126a`（PR #81 / Wave 0 合入后）。
- 本地验收状态：通过；合入 / 发布状态：未合入、未发布。
- 部署边界：未连接、未重启、未部署 `192.168.35.17` 或 `192.168.35.19`。

## 完成内容与变更文件

1. `backend/bid-core/icg/domain/deviation_renderer.py`（新增）：确定性偏离表装配引擎。显式 `columns[*].semantic_role` 优先路由；旧样表仅在缺少显式角色时做结构语义回退；响应状态读取 `effective_response_type` 与 `commitment_ledger` SSOT；核心实质性条款的资料缺口统一显示 `无偏离（资料缺口，须人工确认）`，系统不自动产出负偏离；`section_page_ref` 统一输出 `详见第 [[ref:task_id]] 节`；`deviations_only` 在 `effective_response_type` 投影后过滤；无独立 `remark` 列且状态列表头为“偏离说明”的五列旧表，只把正/负偏离的 `deviation_reason` 与状态合并，显式纯状态枚举列保持原样。
2. `backend/bid-core/icg/domain/export_service.py`：新增 `technical_export_parts` 单轨导出装配，挂载的 `deviation_table` 节原位替换为确定性表格，独立附件仍稳定产出；正文导出携带 `task_id -> 实时章号` 渲染选项；技术分册生成卷首索引 XML；导出前收集 dangling anchor 审计；技术内部稿和双卷导出均接入结构 QA validator；通用导出路径在章节装配与附件插入行号计算前先净化 `[证:...]` 等内部引用，导出 QA 继续作为硬门禁兜底。
3. `backend/bid-core/icg/domain/cross_dedupe.py`：跨章去重承接句优先使用 `format_section_ref(task_id)` 输出动态锚点；无 `task_id` 的历史场景保留静态节号回退。
4. `backend/bid-core/icg/domain/scoring_index_docx.py`（新增）：按技术 / 商务 / 价格全评分项合成卷首《评标索引表》。叙述型技术项生成 `_Sec_*` 章节超链接与 `PAGEREF` 域；混合型双链标注技术分册和商务证明材料；纯举证 / 商务项指向商务分册；价格项指向报价文件 / 开标一览表；多子项按叶子小节逐行精确映射并继承子项分值；同一评分项映射到多个叶子且没有任何独立子项分值时，只打印一次父分值并汇总多个章节/页码。
5. `backend/bid-core/icg/infra/docx_style.py`：正式编号标题写入 `_Sec_*` 稳定书签，已确认四级标题也可引用但不改变 TOC 一至三级深度；正文、列表和表格单元格中的 `[[ref:task_id]]` 渲染为 Word 原生内部超链接；偏离表专用的整格 `详见第 [[ref:task_id]] 节` 同时补写 `PAGEREF` 页码域；未知锚点安全降级为“相关章节”；卷首索引 XML 插入目录之后、正文第一章之前；`settings.xml` 继续保持 `w:updateFields=true`。
6. `backend/bid-core/icg/infra/docx_markdown.py`：`Block` 增加 `bookmark_id` 与 `cell_xml_runs`；表格单元格保留合法闭合粗体 runs，供 Word 原生 `<w:b/>` 渲染；已确认目录标题身份传入渲染层，带逗号等标点的确认标题不被伪标题启发式降级，也不参与正文编号重排。
7. `backend/bid-core/icg/domain/export_sanitizer.py`：启用卷首索引后旁路旧 `inject_scoring_scorecard`；`strip_literal_stars` 改为只剥孤立未闭合星号、单星号强调与行首伪标题星号，保留合法闭合 `**核心短语**`；数字间乘号 `7*24` / `5*8` 不误伤；SQL / 命令行通配符（如 `SELECT * FROM`、`count(*)`、`*.log`）在导出正文中保留。
8. `backend/bid-core/icg/domain/export_qa.py`（新增）：`verify_docx_structure` 解析 `word/document.xml` 与 `Heading1～Heading4`，核验确认目录标题按序出现、同父级编号连续、无跳号、无跨级悬空；表格单元格禁超长裸占位符，全篇禁 `[[ref:`、`[标:`、`[片:`、`[证:` 残留；孤立拉丁词仅作审计提示，并执行四层白名单（工程标识符、taxonomy 产品/工具词、`tech_vocab.json` 缩写、本标原文词）。
9. `backend/bid-core/icg/infra/blob_store.py` 与 `backend/bid-core/icg/domain/export_batch.py`：`put_blob` 升级为同目录 `.tmp-*` 写入、`flush + fsync`、可选 validator 重开磁盘文件校验、`os.replace` 原子转正，异常在 `finally` 清理临时文件；导出批次全部渲染成功后统一落盘，任一册 QA 失败整批失败。
10. `tests/backend/test_iss084_deviation_and_index_docx.py`、`tests/backend/test_iss084_export_qa_atomic.py`（新增）：14 + 18 例独占合成回归，覆盖语义列路由、零自动负偏离、冻结承诺并入、锚点超链接、卷首索引、原生粗体、评分卡旁路、QA 正反向结构用例、拉丁白名单、validator 失败清理与批次集成。
11. `tests/backend/test_iss083_cross_dedupe.py`、`tests/backend/test_iss079_export_verify.py`：经用户在本轮明确授权，仅最小更新已被定稿契约取代的断言（静态承接句 → 动态锚点；全量剥星 → 保留合法闭合粗体），未改测试流程或其他断言。

## 验收结果

逐项命令、输出与局限见[验证记录](../testing/iss084-t03-verification.md)。摘要：

- 指定极速 pytest：`76 passed`。
- 封板补充导出兼容回归（旧偏离导出、精度导出、technical-only 兼容）：`38 passed`；此前完整补充导出回归为 `52 passed`。
- `python backend/bid-core/smoke_t06.py`：通过，双卷下载、权限、过期快照与 Word 布局检查均通过。
- `python backend/bid-core/export_openapi.py --check`：通过，契约零漂移。
- `node scripts/check-project-governance.cjs`：通过。
- `node --test tests/governance/*.test.cjs`：`12 pass / 0 fail`。
- `git diff --check`：通过。

## 项目进度

- 本卡（PR-3）完成本地实现与验证，最高 in-review；未自行标 done。
- Wave 1 其余并行卡（T01 / T02 / T04）不在本卡范围内；本工作区存在其他并行智能体未提交修改，本卡提交时只逐文件暂存本卡文件与经授权的两处测试断言更新。
- 下一任务：PR CI 与 QA/PD 复核；T05 待 T01～T04 全部合入后做端到端合龙。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡实现既定导出与防废标能力，不改 PRD 范围、页面、角色或业务规则 |
| ROADMAP | 无影响：属于 ISSUE-084 内部 Wave 1 实施，不改里程碑出口与统一发版顺序 |
| ARCHITECTURE | 无正文修改：新增模块仍归入 `domain/` 与 `infra/` 既定边界；详细设计已在定稿 spec 登记 |
| Issue 看板/详情 | 本卡不修改共享 `issues/index.md` / `issues/ISSUE-084.md`；状态由 Wave 2 统一收口，避免并行索引冲突 |
| TASK_BOARD / PROJECT_STATUS | 本卡不修改共享看板；状态在交付文档如实记录为 in-review |
| DOCUMENT_INDEX | 无新增文档路径；本卡只覆写 PR-0 预建并注册的三份文档桩 |

## 风险与后续

- 导出 QA 对“确认目录标题 100% 出现”的硬门禁带历史兼容口径：整册完全没有编号标题的旧手工分册不被反向硬套新目录；一旦文档进入编号标题结构，缺失、跳号、悬空仍硬阻断。
- 拉丁词检查是审计提示，不阻断导出；四层白名单外的普通英文残留需要人工润色复核。
- 旧 `technical_volume.export_parts` 文件本身未按互斥红线修改；本卡在 `export_service.py` 使用新单轨装配。并行 T02 的鸭子类型软接入口已验证可调用 `render_deviation_section_markdown`，最终合龙由 Wave 2 检验。
- 全部为合成数据、本地单元 / 集成与 smoke 验证；未连接真实 RAGFlow、真实内网模型或生产 MySQL；未进行三行业真机终验。
- 本卡最高 in-review，不建议 PM 标 done；待 QA 签署、PD 产品验收、CI 与 Wave 2 联调复核。

## rc3 Part 2 补充记录（2026-12-28）

正文/账本/人工状态联合提炼偏离表与内审稿回执。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
