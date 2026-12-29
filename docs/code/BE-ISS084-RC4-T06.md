# BE-ISS084-RC4-T06：偏离追溯、目视与 Word代码说明

关联 [ISSUE-084](../../issues/ISSUE-084.md)、[交付](../delivery/BE-ISS084-RC4-T06.md)、[验证](../testing/iss084-rc4-t06-verification.md)。

## 入口与数据流

核心模块：deviation_renderer / technical_response_distill / response_trace / scoring_index_docx / technical_deviation_llm / technical_section_prompt / redline_board / export_sanitizer / docx_markdown。

偏离追溯基于当前正文和有效事实，缺项/缺证不伪装合规、不自动判负偏离，模板关键行显式人工核验；可信同租户已确认当前资料与当前小节实际消耗句柄核对，未消费/伪造/跨节旧引用不计为证据；商务价格独立处置。评分目视实际挂载、承诺函编号检查、SQL wildcard、引用语法与 Word 结构保护，未获准偏离说明不借备注回流。正式独立偏离附件与门禁原子保存。

## 局限

开发 121、消费追溯和评分索引 59 定向通过，合成 Word XML 和正式 HTTP 附件验证。全条款偏离仍有服务期等复杂语义待核/明确阻断，真实目视及 Word/WPS 物理页码待验收。

## 二轮审查补充

旧无目录的明确挂接正文和商务非引用材料分别标识；当前目录缺挂载不冒充响应。 见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。
