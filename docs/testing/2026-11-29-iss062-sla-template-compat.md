为什么有这个文件：登记 ISSUE-062 终审热修的命令结果、真实 8710 实证、扫描发现和未覆盖限制。

它解决什么问题：区分代码兼容验证、测试残留清理验证与尚未获授权处理的脏数据。

# 2026-11-29 ISSUE-062 SLA 模板与附件兼容热修验证

| 项目 | 内容 |
|---|---|
| Issue / Task | [ISSUE-062](../../issues/ISSUE-062.md) / [P0-SLA-TEMPLATE-COMPAT-HOTFIX](../tasks/P0-HOTFIX.md#p0-sla-template-compat-hotfix) |
| 分支 | `fix/pre-release-hotfix` |
| 服务 | `http://127.0.0.1:8710`，`VITE_DEMO=0`，真实 MySQL `127.0.0.1:3407/icg` |
| 结论 | 热修目标通过；`sla-hot / zz-order / aa-order / att-hot` 四条合成残留已按授权清理，8710 保持 200 |

## 执行结果

| 验证 | 结果 |
|---|---|
| `python -m pytest tests/backend/test_sla.py -q` | 44 passed |
| `python -m py_compile backend/bid-core/icg/domain/sla.py backend/bid-core/icg/domain/attachments.py tests/backend/test_sla.py tests/backend/test_export_template_attachments.py tests/backend/test_iss059_backend_hotfix.py` | 通过 |
| `python -m pytest tests/backend/test_iss059_backend_hotfix.py -q -m "not mysql"` | 9 passed, 2 deselected |
| `python -m pytest tests/backend/test_export_template_attachments.py::test_legacy_attachment_missing_current_fields_is_normalized_on_read -q` | 1 passed |
| `python -m pytest tests/backend/test_export_template_attachments.py -q` | 8 passed, 3 failed；3 个失败均为既有主流程商务条款响应为空导致 `MATRIX_RESPONSE_MISSING`，本轮按用户要求不改主流程 |
| `python backend/bid-core/export_openapi.py --check` | 通过，100% consistent |
| `node scripts/check-project-governance.cjs` | 通过，911 份 Markdown、523 项任务、62 项 Issue |
| 8710 `/health` | 200，`repository=mysql`、`persistent=true` |
| `alpha-manager / <本地验证测试口令，已脱敏>` 登录 | 200 |
| `sla-hot` 未删除时 GET `/api/v1/sla/templates` | 200；返回 1 条，`version_no="1"`、`edition="standard"`、`service_hours="h7x24"`、`body_text=""`、`reason=""` |
| 删除授权的 `sla-hot` 后 GET `/api/v1/sla/templates` | 200；数据库 `sla_template` 行数 0 |
| GET `/api/v1/library` / `/api/v1/jobs` / `/api/v1/projects` | 均 200 |
| 附件残留未删除时 GET `/api/v1/library/zz-order/attachments` | 200；`att-hot` 归一化为空文件名、`kind="unknown"`、`size_bytes=0`、`page_count=1`、空上传人与空上传时间、`revision=1` |
| 删除 `zz-order / aa-order / att-hot` 后 GET `/api/v1/library` | 200；返回 9 条，不含 `zz-order / aa-order` |
| 删除后数据库复核 | `zz-order / aa-order / att-hot` 直接行不存在；`service_store.attachments` 空条目已移除 |

## `sla-hot` 来源与清理

`sla-hot` 只在 `tests/backend/test_iss059_backend_hotfix.py` 的 `test_mysql_hot_project_state_matches_full_fingerprint_with_legacy_json_and_entry_order` 中作为合成夹具播种；仓库内没有业务代码或生产迁移生成该 ID。已在该测试补 `finally` 清理。

实跑 MySQL 标记用例时，清理逻辑生效：`icg_hotfix_repro` 与 `icg_hotfix_verify` 中 `sla-hot / zz-order / aa-order / att-hot` 均为空。该用例自身仍失败，失败原因是既有主流程商务条款响应为空触发 `MATRIX_RESPONSE_MISSING`；这不是本次兼容修复引入，也不能把该 MySQL 用例写成通过。

## 3407 同类残留扫描

`icg.demo_state_entry` 扫描结果：

- `sla_template`：原本仅 `sla-hot` 缺 5 个契约字段；已按用户授权删除。
- `library`：`zz-order / aa-order` 缺 `reason, usable_as_evidence` 原始字段，但 `/api/v1/library` 输出层已有 `reason` 默认与 `usable_as_evidence` 计算，实测 200，不构成同类列表 500。
- `job`：未发现缺 `id/project_id/type/status` 的条目，`/api/v1/jobs` 实测 200。
- `service_store.attachments`：`att-hot` 缺 `filename, kind, size_bytes, page_count, uploaded_by, uploaded_at, revision` 等附件契约字段；`GET /api/v1/library/zz-order/attachments` 实测 500（追踪号 `cdde93e4f7494fb0b81f653354b41965`）。
- `zz-order / aa-order / att-hot` 与 `sla-hot` 同属同一 MySQL 热路径测试合成夹具；用户已明确授权删除，四条残留均已从本地 `icg` 库移除。

## 限制

- 未做前端浏览器点击复核；本轮验证为真实服务接口级。
- 未创建 PR、未合并、未发布；`MATRIX_RESPONSE_MISSING` 主流程失败点按用户要求保持不处理。
- 8710 保持运行，供用户继续全功能核对。
