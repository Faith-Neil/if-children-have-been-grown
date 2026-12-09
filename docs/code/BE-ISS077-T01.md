# BE-ISS077-T01 代码说明

抽取 token 预算提升、截断 JSON 安全挽救与逐块审计、主抽取评分原文核验、防降质误确认与旧版 sidecar 清理。

实现保持通用规则，不包含具体机构、项目或单行业特例；未修改知识库与 RAGFlow 冻结面。详细变更见分支两次提交。


## 封板追加实现
降质人工复核、同源重试、评分兜底截断降质和端到端 `parse_confirmed=False` 编排闭环。 OpenAPI 增加工作区与 parse review 的降质/评分截断透出字段，前端同步类型；未触碰知识库、RAGFlow 或核心检索冻结面，未加入机构、项目或行业特例硬编码。

最后精准封板复核确认链路：`parse_review` 在人工处理完阻断项后返回 `can_confirm=True`，`confirm_parse` 只负责把已人工复核的解析标记为确认，合规检查不再保留 `PARSE_NOT_CONFIRMED`。本轮只修正 `test_technical_digest.py` 的合成原文夹具与 quote，使旧测试适配主抽取防编造核验；生产核验门禁未放宽。
