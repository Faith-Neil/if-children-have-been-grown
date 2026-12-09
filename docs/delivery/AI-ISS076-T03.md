# AI-ISS076-T03 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | AI-ISS076-T03 |
| 状态建议 | in-review；建议 PM 复核后标 done |
| 关联 Issue | [ISSUE-076](../../issues/ISSUE-076.md) |
| 代码说明 | [../code/AI-ISS076-T03.md](../code/AI-ISS076-T03.md) |
| 验证记录 | [../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md](../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md) |

## 实际完成

1. 新增 `knowledge_anonymize.py`：通用交付物短名排除的资料标题变体、外项目专名删除式 `scrub_names`、中文自然句柄（参考实践/故障处置参考/同类服务参考）、句柄回链与知识库标题泄露清单。
2. 新增 `industry_profile.py` 与 `taxonomy/industry_lexicon.json`：10 个行业通用词表、本标行业画像、异行业词识别与句级剥离；`materials`、`fault_cases` 与 `history` 均接入跨行业剥离。
3. `select_for_prompt` 在 fragment/gate 后、主题与预算前执行跨行业剥离，审计记录 `cross_domain_stripped` 与剥离词。
4. `render_knowledge_blocks_with_handles` 匿名渲染知识块：文件名、chunk/document id 不进 Prompt；写卷侧把 `handles` 写入 `rag_audit` 并在 `produce_section` 后 `relink_handles`。
5. 历史资料 Prompt 改为「外项目专名一律省略不写，不得用相关机构、某甲方等代称替代」；删除「农信」特例；`mask_foreign_names` 保留为兼容包装但内部改为删除式清洗。
6. 「本标切片」规范化为「招标原文要点」并保留 `BLOCK_ALIASES` 输入兼容；系统提示补充总人数/驻场人数与软件版本约束。
7. `export_sanitizer.strip_internal_markers` 支持介词+引用复合尾缀（中的/内的/所述的/所示的/所列的）、内部标签括注、中文匿名句柄、行内「需要核对」；`[标:]` 引用保留为「招标文件」语义。
8. 核验器新增内部标签、`本标切片`、脱敏占位词（相关机构/某甲方/某单位等）、非通用知识库标题泄露与跨行业词残留警示。

## 验收证据

- 新增 `tests/backend/test_iss076_kb_anonymize.py`：8 passed，覆盖标题排除、句柄、回链、复合尾缀、跨行业 history/materials、泄露核验、块名别名、删除式清洗。
- `test_iss068_volume_blueprint_prompt.py`：19 passed。
- `test_tv_m0_t29_precision_export.py` 两个受影响导出净化用例 + 新增 T03 用例合并复跑：10 passed。
- 冻结面回归 `test_kb_admin.py`、`test_iss067_final_closure.py`、`test_iss067_session_lock_docx_degrade.py` 与 `test_tv_m0_t26_verifier_schedule.py` 合并复跑 45 passed。

## 存量测试断言对照

| 文件/断言 | 原断言 | 新断言 | 原因 |
|---|---|---|---|
| `test_iss068_volume_blueprint_prompt.py` 裁剪块名 | `本标切片` 进入 dropped_blocks | `招标原文要点` 进入 dropped_blocks | 块名规范化，旧名只作输入别名 |
| 同文件 Prompt 标题 | 输出含 `【本标切片】` | 输出含 `【招标原文要点】` | 避免内部块名进入导出与泄露核验误报 |

## 追加修复

- 关联回归发现旧兼容函数 `mask_foreign_names` 直接调用方仍依赖占位遮罩语义；已恢复该兼容包装原语义，同时新生成 Prompt/偏离表继续使用 `scrub_names` 删除式清洗。通用交付物短名排除单测补齐 7 个标题。
- 追加关联回归：67 passed。

## 限制与风险

- 本轮验证为合成样本与单元级回归，不声称真实 RAGFlow/真机项目已完成验证。
- 跨行业词表是通用初版，误剥离风险由审计 `foreign_terms` 与后续真实语料回归继续校正。
- 建议 PM 复核验证记录后决定是否标 done；复核前保持 in-review。
