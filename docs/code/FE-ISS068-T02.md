为什么有这个文件：解释 FE-ISS068-T02 的代码改动与排障入口。

# FE-ISS068-T02 代码说明

## 结构

`paper-markdown.ts` 字面 `<br>` 到 hardBreak 的解析、序列化和偏移映射；`CoverageView.tsx` 独立 info Alert 消费 `plan_validation.warnings`。

## 关键设计

- 确定性规则优先，不把结构判断、事实口径或预算裁剪交给模型自由发挥。
- 检索预取只读workflow浅拷贝；注入决策、用量账本、foreign entity 收集和事件全部在主线程执行，避免后台线程形成第二真相源。
- history 作为公司过往同类服务响应参考，复用成熟响应机制；具体事实以全局项目事实表和本标切片为最高优先级。

## 排障入口

- 后端定向：`python -m pytest tests/backend/test_iss068_*.py -q`
- 写卷联动：`python -m pytest tests/backend/test_section_stream.py tests/backend/test_iss065_writing_quality_and_sanitizer.py -q`
- 前端权威：`pnpm --dir frontend/web test`

合后状态 done；PR #64 已合入 main（merge commit `ed7dcd3`），详细验收见 `docs/testing/iss068-volume-coherence-rag-docx-2026-12-03.md`。
