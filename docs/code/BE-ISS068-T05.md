为什么有这个文件：解释 BE-ISS068-T05 的代码改动与排障入口。

# BE-ISS068-T05 代码说明

## 结构

`technical_rag_consume.py` 三路 select/record/render 契约；`technical_rag.py` raw 检索兼容包装；`writing_knowledge_prompt.py` history 项目专属事实剥离。

## 关键设计

- 确定性规则优先，不把结构判断、事实口径或预算裁剪交给模型自由发挥。
- 检索预取只读workflow浅拷贝；注入决策、用量账本、foreign entity 收集和事件全部在主线程执行，避免后台线程形成第二真相源。
- history 作为公司过往同类服务响应参考，优先提供成熟响应方案、服务流程与保障机制；旧项目专属实体与指标仍以本标事实为准；事实以全局项目事实表和本标切片为最高优先级。

## 排障入口

- 后端定向：`python -m pytest tests/backend/test_iss068_*.py -q`
- 写卷联动：`python -m pytest tests/backend/test_section_stream.py tests/backend/test_iss065_writing_quality_and_sanitizer.py -q`
- 前端权威：`pnpm --dir frontend/web test`

合后状态 done；PR #64 已合入 main（merge commit `ed7dcd3`），详细验收见 `docs/testing/iss068-volume-coherence-rag-docx-2026-12-03.md`。
