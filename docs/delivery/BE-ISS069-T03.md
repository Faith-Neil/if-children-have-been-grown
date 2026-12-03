为什么有这个文件：记录 BE-ISS069-T03 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯；状态最高推至 in-review，由 QA/PD/PM 验收后收口。

# BE-ISS069-T03 交付：蓝图/滚动记忆机器记号与 prompt 回声泄漏封死

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #65 已合入 main（`bb91903`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-069](../../issues/ISSUE-069.md) |
| 任务卡 | [ISS069-CQ-MAINCHAIN-FIXES](../tasks/ISS069-CQ-MAINCHAIN-FIXES.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS069-T03 |
| 代码解释 | [代码说明](../code/BE-ISS069-T03.md) |
| 验收 | `test_iss069_memory_prompt_leak.py` 9/9；iss068_volume_blueprint_prompt/iss066_sanitizer 无回归。 |
| 项目进度 | done。合并聚焦测试（4 定向 + 全部受影响存量套件）实跑 0 failed；终板定向门禁 66 passed / 0 failed；OpenAPI 零漂移；治理检查通过；PR #65 已合入 main（`bb91903`），按用户/PM 合后指示收口。 |
<!-- task-delivery:end -->

## 实际修改

1. `technical_blueprint.py`：`render_memory_block` 不再输出 `label（编号）` 机器记号，同主题跨节去重，表格管道签名不进 prompt；`extract_section_memory` 概述/总体架构节不再凭正文词频≥2 抢占 themes_written。
2. `technical_section_prompt.py`：`_cross_text` 删逐字示例句（「例如按第9节…」示例句），owner 缺失时不再输出字面量「主责章节」；SECTION_SYSTEM_V2 增条款号引用禁令。
3. `technical_volume.py`：`_chapter_running_summary` 先按原始行拦表格行，再剥列表符号——修复 lstrip 吃掉行首 `|` 绕过跳过逻辑的污染放大回路。
4. `export_sanitizer.py`：`_META_STRONG` 补 `主责章节|不额外承诺|不新增资源承诺|杜绝.{0,6}超额承诺|已在前文详述|本节不再重复`。

## 有意修改的存量断言对照

无存量断言修改。



## 验收证据

`test_iss069_memory_prompt_leak.py` 9/9；iss068_volume_blueprint_prompt/iss066_sanitizer 无回归。真实样板（重庆中烟五标段清缓存重解析+重生成）为全链路总验收，随 PR 汇报。

## 限制

- 真实样板全链路重生成需内网模型环境，本地以合成 fixture + 真实招标文件样例行验证。
