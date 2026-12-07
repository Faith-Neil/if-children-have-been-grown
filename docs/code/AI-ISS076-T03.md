# AI-ISS076-T03 代码说明

## 修改摘要

- 新增 `backend/bid-core/icg/domain/knowledge_anonymize.py`：资料标题变体、删除式专名清洗、中文匿名句柄、句柄回链、知识库标题泄露清单。
- 新增 `backend/bid-core/icg/domain/industry_profile.py` 与 `backend/bid-core/icg/taxonomy/industry_lexicon.json`：通用行业画像和异行业句级剥离。
- 修改 `backend/bid-core/icg/domain/technical_rag_consume.py`：跨行业消费决策、匿名知识块渲染与 handle_map。
- 修改 `backend/bid-core/icg/domain/technical_volume.py`：画像传入、handles 审计、生成后回链、偏离表改用删除式清洗。
- 修改 `backend/bid-core/icg/domain/writing_knowledge_prompt.py`：历史资料禁令、Prompt 去文件名/内部 id、删除农信特例。
- 修改 `backend/bid-core/icg/domain/technical_section_prompt.py`：「招标原文要点」规范名、旧名别名、系统提示约束。
- 修改 `backend/bid-core/icg/domain/export_sanitizer.py`：复合尾缀、内部标签、中文句柄与行内核验标记清理。
- 修改 `backend/bid-core/icg/domain/technical_verifier.py`：内部标签、占位词、知识库标题与跨行业残留核验。
- 新增 `tests/backend/test_iss076_kb_anonymize.py`；更新 `tests/backend/test_iss068_volume_blueprint_prompt.py` 两处块名断言。

## 设计要点

匿名句柄只在 Prompt 内可见；正文落库前材料族句柄回链为 `[片:source_id]`，历史参考句柄删除，导出层再统一清除内部引用。这样模型能区分资料来源，但用户正文不会暴露知识库文件名或历史甲方。
