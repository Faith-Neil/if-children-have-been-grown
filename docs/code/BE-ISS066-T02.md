为什么有这个文件：说明 BE-ISS066-T02 的 Prompt、RAG 与质检改动。

它解决什么问题：让复核者核对事实红线和资料注入边界是否严格落地。

# BE-ISS066-T02 代码说明

## 结构

- `technical_volume.py`：SECTION_SYSTEM 与生成规则写入全局事实表最高基准、缺项禁编、禁水平线/裸井号/元话术、工具型产品简介边界。
- `writing_knowledge_prompt.py`：materials 注入导语限定工具型产品简介只能作为我司后台运维支撑工具点题。
- `technical_rag.py`：识别知识产权/履约信用/类似业绩/人员职责/服务周期与退场等无关章节，过滤 products 或通用产品简介切片，并记录 `product_intro_suppressed`。
- `technical_quality.py`：日志留存按天归一化做跨章冲突检测；高频未登记项目负责人/项目经理姓名检测；疑似伪造合同编号与未证实历史案例日期提示。

## 关键边界

全局事实表已登记姓名通过 `_workflow_source_corpus` 放行；未登记且跨 3 节以上高频出现的姓名才警示。合同编号/案例日期只提示人工核验，不自动删除，避免误伤真实业绩。

## 验证

`tests/backend/test_iss066_sanitizer_and_fact_guard.py` 7 passed；直接或受影响后端聚焦回归 190 passed。
