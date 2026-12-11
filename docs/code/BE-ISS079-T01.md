为什么有这个文件：说明 BE-ISS079-T01 三笔提交的实际代码改动、入口调用关系、数据状态与限制。

它解决什么问题：避免只看到文件清单却不知道每处修改的原因、过程和边界。

# BE-ISS079-T01：代码解释

- 对应任务、Issue、交付文档：[任务卡](../tasks/ISS079-WRITING-QUALITY-DEAI-SANITIZATION.md#be-iss079-t01)；[ISSUE-079](../../issues/ISSUE-079.md)；[交付](../delivery/BE-ISS079-T01.md)
- 日期、实际代码路径、提交 / PR：2026-12-11 起；分支 `feat/iss-079-writing-quality-de-ai-and-sanitization`；提交与 PR 待补登

## 改了什么以及为什么

进行中。按任务卡分三笔提交：Commit 1 解析净化与防穿透（`technical_clause_cleaning.py`、`technical_clause_extract.py`、`scoring_table.py`、`knowledge_anonymize.py`）；Commit 2 写作引擎升级（`technical_blueprint.py`、`technical_volume.py`、`technical_section_prompt.py`、新增 `industry_writing_guide.py` 与 `text_humanizer.py`）；Commit 3 导出与质检（`export_sanitizer.py`、`icg/infra/docx_markdown.py`、`technical_verifier.py`、`metric_slots.py`）。每处修改的动机与实现随提交补登。

## 入口和调用顺序

待补登。

## 数据与状态

待补登。

## 关键判断与异常

待补登。

## 验证与限制

见[验证记录](../testing/iss079-writing-quality-deai-sanitization-2026-12-11.md)；未覆盖真实全量重生成与生产重部署。
