# BE-ISS078-T01 交付说明

| 项目 | 内容 |
|---|---|
| 状态 | in-review |
| 日期 | 2026-12-10 |
| PR | [PR #71](https://github.com/Faith-Neil/if-children-have-been-grown/pull/71)（未合并） |
| 关联 | [ISSUE-078](../../issues/ISSUE-078.md)、[任务卡](../tasks/ISS078-PARSE-GRANULARITY-TRUNCATION-SPLIT.md#be-iss078-t01) |

## 实际完成

1. 目录残片：三点、全角省略号、点号空格混排及无尾页码短目录行进入 `toc_line`；多来源/`regex_patch` 行不再因硬信号白名单漏过滤。
2. 规则兜底目录：同一主题超过 4 条挂载时聚合为一个可生成叶子。重庆旧快照为 `outline_source=rule`、`tree_model_failed=true`、`outline_reason=模型目录编排已失败，当前目录是规则草稿；请点击「重新生成目录」重试。`；用最新规则重放后为 24 个标题 / 13 个任务，替代旧快照 63 个标题 / 53 个任务。
3. 身份：通用表单字段标签黑名单生效；“表头行 + 下一行值行”的纵向表单可恢复真实项目名与代理机构；纵向扫描只接受裸字段标签，`项目名称：值` 这类行内键值不会被下一行内容覆盖；值行允许右侧空单元格被 DeepDOC 裁短，但拒绝列数多于表头或值格本身是字段标签的错位行。
4. 评分行状态机：空名单元格先尝试从同行相邻名称列回退，再执行残片过滤；`培训`、`运维`、`售后` 等合法两字评分项保留，以 `的` 开头且无法补全的断行残片仍拒绝。
5. 评分归并：短名前缀/程序性细则归并只在跨解析源、同页、分值兼容且 quote 指向同一评分行时发生；同源相邻独立评分项即使名称有前缀关系也不吞并。
6. 评分总分与业务要点分离：每个评分项只有一条代表行承载总分；经原文证据核验的有效业务要点以 `score_point=True` 的无分值评分要点行保留、进入父评分项同一 S 清单组并可挂载，`scoring_count` 与总分统计只计带分值代表行。`build_digest` 不再把父项分值/名称/细则从表格 quote 回填到纯子要点；带已核验总分的合并代表行优先于 `score_point` 标记并强制恢复为 `score_point=False`，纯子要点历史污染分值仍清回空；扣分、封顶、证明材料、报价、业绩等说明性要点仍不独立成行。
7. 评分核验：OCR 跨列插入或格内断字时，`verify_llm_scoring_items` 在精确 quote 失败后使用保持先后顺序的高覆盖近似定位；分区总分不再借给具体评分项，也不吞掉同一物理行内的真实评分项分值。证书/人数/经验年限等客观人员加分、客观业绩与报价项在进入技术评分矩阵前拒绝。
8. 截断：高密度抽取块尾部 JSON 截断时按行对半拆分重试一层；第二半携带最近页锚、活跃 Markdown 表头和中点 1～2 行重叠；两半成功时合并首轮截断前已 salvaged 的完整条目与两半结果。首轮或任一半 `finish_reason="length"` 时，即使 JSON 语法闭合也按截断处理；只有两半均为有效 JSON 且均非 length 才清除降质。
9. 溯源与去重：已核验 `criteria` 不再拼接模型 `points`；无法在同页证据中有序定位的要点不生成挂载行。带分值代表行与同前缀 `score_point=True` 子要点不做前缀吞并，只有完全相同文本仍精确去重。
10. 单位：`分贝` 不作为分值边界。

第三轮 Review 收口补充：健康检查类同一事项同时命中评分代表行与子要点时，合并行保留 8 分并进入 `scoring_criteria`；HTML 表格值行尾部空单元格被裁短时，纵向身份提取仍可取得项目名。最终补充：不同 `score_item` 的同文本代表行/子要点不再跨项合并；非身份列的行内 `标签：值` 不误拒整行；HTML 表格保留空行边界，显式行内项目名优先于相邻表格纵向推断。

## 验证证据

- `tests/backend/test_iss078_parse_granularity.py`：30 passed。
- ISS076/077/078 回归：198 passed。
- 评分、身份、清洗、挂载、目录、digest、response_plan、coverage、technical_assistant 等合并受影响套件：280 passed。
- `python backend/bid-core/smoke_t06.py`：exit 0。
- `python backend/bid-core/export_openapi.py --check`：exit 0，契约一致。
- `node scripts/check-project-governance.cjs`：exit 0。
- `node --test tests/governance/*.test.cjs`：exit 0。
- `git diff --check`：exit 0。
- 离线对照：`C:\tmp\icg-validation-dd68d9e\iss078-offline-comparison.json`。两条重庆目录残片重清洗均为 `fragment_filtered/toc_line`；HSZC 评分投影仍为 2 行 / 60 分；第 26 页双轨协同结果见下节。

## 第 26 页双轨协同离线对照

输入为本机 `C:\tmp\cq-pages.json` 第 26 页原文与一次 3200-token 只读真实 Qwen 探测，不写生产库。探测 `finish_reason=stop`、`completion_tokens=2245`。

- 纯规则侧：2 行 / 9 分，未产出 `的理解` 等断行残片；按用户拍板，不再让纯规则单独强解跨列交错 OCR。
- 双轨协同：模型给出 7 条候选评分项；经核验、归并、客观项过滤后接受 4 条技术评分项，合计 30 分（14 + 4 + 5 + 7），无 `的理解` 残片、无重复叠加；最终收口后仍保持 4 项 / 30 分。
- 客观/商务项：人员配置实力、投标人业绩、投标总报价均以 `objective_or_price_item` 拒绝，不进入技术评分矩阵。

## 限制

未写生产库，未重启生产服务，未重启重庆中烟全量生成。HSZC / 德阳快照仍缺完整逐页原文，相关路径不能伪报为真实全文重跑；第 26 页结论来自真实 OCR + 真实只读模型探测的离线后处理。建议 PM 复核后才可标 done。
