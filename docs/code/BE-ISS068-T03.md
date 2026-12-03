为什么有这个文件：解释 BE-ISS068-T03 的代码改动与排障入口。

# BE-ISS068-T03 代码说明

## 结构

`technical_fact_prefill.py` 通用词表与条件排除审计；`technical_fact_sheet.py` 自动值/人工值合并；`technical_verifier.py` 越界技术栈比对。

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

- `_STACK_RE` 对别名及可选版本整体要求 ASCII 右边界，防止在更长英文词中间命中短别名。
- `build_global_fact_sheet` 的 SLA 自动候选使用 `_first_meaningful_nonempty` 逐个过滤占位句；人工保存值仍优先，不被自动值覆盖。

## PR #64 二次 review 修复入口

- 技术栈版本模式支持 `c/C`、`g/G`、`i/I` 合法后缀，兼容 `Oracle19c` 粘连写法与 `Oracle 19c` 空格写法；ASCII 右边界仍在完整版本匹配后生效。

## PR #64 封板补丁入口

- 技术栈版本组中的分隔空白使用行内 `[ \t]*` 且整体可选；无版本号时只匹配别名自身，禁止跨 `\n`/`\r` 吞掉下一行编号。
