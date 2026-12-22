为什么有这个文件：记录 BE-ISS084-T03 的真实验证命令、结果、覆盖范围与局限。

它解决什么问题：把本地极速门禁、补充导出回归、smoke、契约与治理检查结果同实现边界分开记录，避免把合成验证误写成生产真机验收或把未完成的全量回归说成已经通过。

# BE-ISS084-T03 验证记录

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务 | [BE-ISS084-T03](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t03) |
| 状态 | in-review |
| 验证日期 | 2026-12-22 |
| 验证环境 | 本机 Windows 工作区；Python 3.12；合成数据 / fake services；未连接真实 RAGFlow、真实内网模型或生产 MySQL |

## 1. 指定本地极速门禁

### 1.1 指定 pytest

命令：

```bash
python -m pytest -q tests/backend/test_iss084_deviation_and_index_docx.py tests/backend/test_iss084_export_qa_atomic.py tests/backend/test_iss083_cross_dedupe.py tests/backend/test_iss065_writing_quality_and_sanitizer.py
```

结果：`53 passed in 7.94s`，exit 0。

覆盖要点：

- 偏离表显式 `semantic_role` 精确路由，长表头“偏离说明表条款”不误判；
- 核心条款资料缺口不自动负偏离，显示 `无偏离（资料缺口，须人工确认）`；
- commitment ledger 冻结值并入本标响应；
- `section_page_ref` 输出 `[[ref:task_id]]`；
- 挂载偏离表节原位替换且不重复拼卷末表；
- `_Sec_*` 书签、内部超链接、`PAGEREF`、卷首索引、混合/商务/价格评分项指引；
- 闭合粗体转 Word 原生 `<w:b/>`，导出 XML 不残留 markdown 双星号；
- 卷首索引启用后旧评分卡补丁旁路；
- QA 连续编号通过、跳号/悬空/缺标题硬阻断、内部标记与超长占位符硬阻断；
- 拉丁四层白名单（含 `MON_GET_DATABASE`、`SQL0964C`、`APT_CONFIG_FILE`、`RTO/RPO` 等）零误报，普通英文残留只提示；
- blob `.tmp` validator 成功/失败路径、fsync、原子转正与失败清理；
- `render_batch` validator 集成与自定义 render 兼容。

### 1.2 补充导出回归

命令：

```bash
python -m pytest -q tests/backend/test_iss079_export_verify.py tests/backend/test_export_batch.py tests/backend/test_export_snapshot.py tests/backend/test_tv_m0_t28_export_deviation.py tests/backend/test_tv_m0_t29_precision_export.py tests/backend/test_technical_only.py::test_technical_only_checks_finalizes_and_exports_one_word_without_merge_checklist
```

结果：`52 passed in 52.65s`，exit 0。

说明：该组用于确认粗体契约更新后的 ISSUE-079 回归、批次原子性、历史快照、旧偏离导出入口、精度导出及 technical-only 手工正文兼容。其中 `test_iss079_export_verify.py` 与 `test_iss083_cross_dedupe.py` 的少量过期断言经用户明确授权后按 ISSUE-084 定稿契约最小更新。

### 1.3 smoke

命令：

```bash
python backend/bid-core/smoke_t06.py
```

结果：通过，exit 0。关键输出：`"passed": true`；E1-E6 smoke members/reference、E7 双卷导出、双卷下载、正文一致、外部人员不可下载、旧导出过期但可下载等检查均通过；`real_model_called: false`。

### 1.4 OpenAPI 零漂移

命令：

```bash
python backend/bid-core/export_openapi.py --check
```

结果：`[OK] OpenAPI contract (demo-v1.json) is 100% consistent with running FastAPI application.`，exit 0。

### 1.5 治理检查

命令：

```bash
node scripts/check-project-governance.cjs
```

结果：`治理检查通过：1107 份 Markdown、582 项任务、84 项 Issue。`，exit 0。

### 1.6 治理检查程序测试

命令：

```bash
node --test tests/governance/*.test.cjs
```

结果：`pass 12 / fail 0`，exit 0。

### 1.7 空白与补丁格式

命令：

```bash
git diff --check
```

结果：exit 0（仅 Git 输出既有 LF/CRLF 提示，无 whitespace error）。

## 2. 结构级实跑证据摘要

单元与集成测试直接解开 docx XML 核验了以下结构：

- 正式编号标题存在 `_Sec_1`、`_Sec_1_1` 书签；
- 卷首《评标索引表》位于目录之后、正文正式章节之前；
- 叙述型与混合型评分项含 `w:hyperlink w:anchor="_Sec_..."` 与 `PAGEREF _Sec_... \h`；
- 偏离表/索引式表格整格章节引用同时写动态页码域；
- 表格与正文合法闭合粗体输出 `<w:b/>`；
- `settings.xml` 已保持 `<w:updateFields w:val="true"/>`；
- validator 在 `.tmp` 文件上重开 Zip，失败时不存在目标快照且 `.tmp-*` 清空。

## 3. 探索性全量后端回归记录（非本卡极速门禁）

曾执行：

```bash
python -m pytest tests/backend -q
```

该轮在共享工作区快照中运行 47 分钟，结果为 `2415 passed, 58 skipped, 12 failed`。逐项核查后：

- 4 例为 `test_iss079_export_verify.py` / `test_iss083_cross_dedupe.py` 中被 ISSUE-084 定稿取代的旧断言；经用户授权最小更新后，相关定向回归已通过；
- 1 例 `test_technical_only.py` 暴露了导出 QA 对无编号历史手工分册过度硬阻断的问题，已在 `export_qa.py` 加入兼容口径并复测通过；
- 其余 7 例集中在 `test_iss076_review_closeout.py` 与 `test_iss083_pr80_seal.py`，对应本共享工作区里其他并行智能体尚未提交/完成的 `technical_clause_extract`、`evidence_gate` 等非本卡文件；本卡不会暂存这些文件，结论需由对应并行 PR 与 Wave 2 合龙复验。

由于该全量轮次发生在上述修正与授权测试更新之前，且共享工作区混入其他并行未提交实现，它不作为本 PR 的干净全量结论；全量回归以 GitHub CI 对本 PR 实际 diff 的结果为准。

## 4. 覆盖范围与局限

已覆盖：

- 确定性偏离表列路由、状态 SSOT、零自动负偏离、承诺冻结值、挂载节替换和独立附件；
- 跨章动态锚点、 dangling anchor 安全降级与审计；
- 卷首《评标索引表》三类评分项路由、`_Sec_*` 书签、超链接、`PAGEREF` 和 `updateFields`；
- 粗体保留、单星/孤立星剥离、数字乘号兼容；
- docx Zip/XML 结构 QA、章节编号连续性、占位符/内部标记硬阻断、拉丁词提示白名单；
- blob `.tmp` + fsync + validator + `os.replace` 原子落盘及失败清理；
- 双卷导出 smoke、OpenAPI 零漂移、治理检查。

未覆盖 / 需后续复核：

- 未连接真实 RAGFlow、真实内网 Qwen 或生产 MySQL；未做涉密/内网部署验证；
- 未人工打开 Word/WPS 检查排版视觉效果、页码刷新提示和打印效果；
- 未做三行业真实招标文件终验；这是 ISSUE-084 Wave 3 范围；
- 未做 T01/T02/T04 全部合入后的端到端合龙；这是 FE-INT-ISS084-T05 范围；
- 本卡最高 in-review，不建议 PM 标 done。
