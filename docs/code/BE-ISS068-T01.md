为什么有这个文件：解释 BE-ISS068-T01 的代码改动与排障入口。

# BE-ISS068-T01 代码说明

## 结构

`technical_volume.py` 续写状态机与 `_continuation_is_fresh_section`；`export_sanitizer.py` 表格/列表/元说明/占位符确定性清洗；`docx_style.py` Heading outline 保留但去掉自动编号。

## 关键设计

- 确定性规则优先，不把结构判断、事实口径或预算裁剪交给模型自由发挥。
- 检索预取只读workflow浅拷贝；注入决策、用量账本、foreign entity 收集和事件全部在主线程执行，避免后台线程形成第二真相源。
- history 作为公司过往同类服务响应参考；具体事实仍以全局项目事实表和本标切片为最高优先级。

## 排障入口

- 后端定向：`python -m pytest tests/backend/test_iss068_*.py -q`
- 写卷联动：`python -m pytest tests/backend/test_section_stream.py tests/backend/test_iss065_writing_quality_and_sanitizer.py -q`
- 前端权威：`pnpm --dir frontend/web test`

合后状态 done；PR #64 已合入 main（merge commit `ed7dcd3`），详细验收见 `docs/testing/iss068-volume-coherence-rag-docx-2026-12-03.md`。

## PR #64 review 修复入口

- `normalize_table_cell_breaks` 的列表前缀正则只在 `-`/`*` 后存在空白时剥离，数字序号点号后不得紧跟数字，避免把负值和小数当列表符号。
- `is_meta_commentary_sentence` 是清洗与 `find_format_defects` 的共用判定；歧义短语“形成互补”必须伴随章节分工/写作规划上下文才算元说明。
