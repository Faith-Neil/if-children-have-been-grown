为什么有这个文件：BE-ISS069-T03 代码级修改说明。

# BE-ISS069-T03 代码说明：蓝图/滚动记忆机器记号与 prompt 回声泄漏封死

## 修改文件与逻辑

1. `technical_blueprint.py`：`render_memory_block` 不再输出 `label（编号）` 机器记号，同主题跨节去重，表格管道签名不进 prompt；`extract_section_memory` 概述/总体架构节不再凭正文词频≥2 抢占 themes_written。
2. `technical_section_prompt.py`：`_cross_text` 删逐字示例句（「例如按第9节…」示例句），owner 缺失时不再输出字面量「主责章节」；SECTION_SYSTEM_V2 增条款号引用禁令。
3. `technical_volume.py`：`_chapter_running_summary` 先按原始行拦表格行，再剥列表符号——修复 lstrip 吃掉行首 `|` 绕过跳过逻辑的污染放大回路。
4. `export_sanitizer.py`：`_META_STRONG` 补 `主责章节|不额外承诺|不新增资源承诺|杜绝.{0,6}超额承诺|已在前文详述|本节不再重复`。

## 回归风险与防回归断言

`test_iss069_memory_prompt_leak.py` 9/9；iss068_volume_blueprint_prompt/iss066_sanitizer 无回归。
