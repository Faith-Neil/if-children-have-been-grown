# ISSUE-077 验证记录

| 门禁 | 结果 |
|---|---|
| 新增 test_iss077_extract_resilience.py | 13 passed |
| 存量评分/解析/挂载/清洗/抽取受影响套件 | 138 passed |
| 扩展回归 | 151 passed, 1 skipped |
| smoke_t06.py | passed=true |
| export_openapi.py --check | 100% consistent |
| 前端 tsc/lint/test/build | 不涉及：OpenAPI 无契约变化 |

覆盖三类合成跨行业形态：标准四列表、单一来源百分比摘要、DeepDOC/OCR 混排长行表。未执行真实招标文件与真实内网模型验证。
