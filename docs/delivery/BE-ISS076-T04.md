# BE-ISS076-T04 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS076-T04 |
| 状态 | in-review |
| 日期 | 2026-12-08 |

## 实际完成

- 新增 `backend/bid-core/icg/domain/metric_slots.py`：把 SLA、人数、周期频次解析为通用槽位，显式区分上限型、下限型与区间型比较，支持分钟/小时/日/月/年、人数和次/年归一，以及中文数字、区间、`不少于/不超过` 等限定。
- 新增 `backend/bid-core/icg/domain/taxonomy/stack_taxonomy.json`，`technical_fact_prefill.py` 从 JSON 加载技术栈别名与上下位本体；新增 `registered_stack`、`stack_entailed`、`unregistered_version`。
- `technical_verifier.py`：
  - 招标原文页扫描 `tender/tech_spec` 全部 pages，识别 2–4 级条号锚点，自身/父级/子项存在即不误报虚构；
  - SLA 劣于招标仍报「与全局事实表冲突」；严于招标不再标事实冲突，而作为「内部响应目标」提示后续章节保持一致；
  - 技术栈上下位蕴涵与未登记版本核验；
  - 人员配置表识别去除 `DBA工程师` 特例；
  - 新增 `refresh_verification` 与 `effective_verify_warnings`。
- `technical_volume.py`：`technical_verify` 统一包含 `summary` 与 `sections`，同时保留顶层 summary 键兼容既有调用；账本新增总人数、驻场人数、巡检、备份、演练，并分组渲染「招标硬承诺」与「内部响应目标」。
- `technical_assistant.py`：核验异常不再静默吞掉，写入 `workflow["technical_verify"]["error"]`；写入后记录正文哈希。
- `technical_fact_sheet.py` 与 `workflow_schemas.py`：新增只读派生 `sla_slots`，同步 OpenAPI。
- `technical_response_plan.py` / `technical_quality.py`：读取覆盖与质量视图时按正文哈希懒重算警示。
- `technical_response_distill.py`：正文量化承诺严格优于招标要求时派生 `exceed`；系统仍不自动产出 `deviate`。

## 验收证据

- `python -m pytest tests/backend/test_iss076_metric_slots.py tests/backend/test_iss076_stack_taxonomy.py tests/backend/test_iss076_verifier_ledger.py -q`：10 passed。
- `python -m pytest tests/backend/test_iss076_*.py tests/backend/test_kb_admin.py tests/backend/test_iss067_final_closure.py tests/backend/test_iss067_session_lock_docx_degrade.py -q`：98 passed。
- 受影响核验/事实/账本合并定向复跑中途结果：124 passed、1 failed；修复 `technical_verify` 兼容形状后，`test_tv_m0_t26_verifier_schedule.py test_iss068_volume_blueprint_prompt.py`：25 passed。
- `python backend/bid-core/export_openapi.py` 已重导出，`python backend/bid-core/export_openapi.py --check`：OK。

## 口径说明

- 存量 `test_tv_m0_t29_precision_export.py` 仍要求检出 `二级故障到场`；本卡没有把它标成「与全局事实表冲突」，而是标为「内部响应目标」，符合「优于招标不算事实冲突、但后续章节必须沿用」的账本语义。断言未删除、未放宽。
- `OracleLinux` 继续按既有防误配测试不作为独立栈识别，未加入词表；这是为防止与 Oracle 版本粘连误判，不是项目特例。

## 限制与风险

- 本轮为单测与静态契约验证，未进行真实本地 Qwen/RAGFlow 联调；真机验证仍需门控环境单独执行。
- `effective_verify_warnings` 已接入覆盖视图与质量评估；消警写路径仍保留原审计语义，最终全量门禁在 T05 后统一复跑。

建议 PM 标 done：暂不，需 T05 完成与最终门禁/QA 签署后再评估。
