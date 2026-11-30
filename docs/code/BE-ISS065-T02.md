为什么有这个文件：说明 BE-ISS065-T02 的模块边界、调用顺序与数据流，方便后续维护。

它解决什么问题：避免后续维护者把净化规则硬编码到单项目事实，或绕过统一正文真相源。

# BE-ISS065-T02 代码说明

| 项目 | 内容 |
|---|---|
| 任务 | [BE-ISS065-T02](../tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t02) |
| 交付 | [BE-ISS065-T02 交付](../delivery/BE-ISS065-T02.md) |
| 状态 | in-review |

## 模块地图

CJK 字间空格折叠；财务状况条款归 qualification；人员表头碎片归 fragment；质量规则 1/7 排除 non_technical、fragment_filtered 与 merged_into。

主要文件：text_normalization.py / technical_clause_cleaning.py / technical_query_plan.py / technical_rag.py / technical_quality.py。

## 调用顺序与数据流

1. 条款/查询输入先经过通用文本规范化，业务含义不变，只消除 PDF 抽取空格噪声。
2. 单节模型正文落库前经过 `normalize_written_markdown`；整册导出前再次经过同一入口，保证编辑台与 DOCX 使用同一正文真相源。
3. 表格修复只做语法结构修复：竖线标准化、续行合并、分隔行与空行补齐；不改写承诺数字或业务事实。
4. 质量检测只读取已生成正文与生效技术条款，拦截的非技术/碎片/合并条款不参与规则 1/7 挂载统计。
5. Volume Writing Ledger 从全局事实表初始化基准口径，逐节完成后提取轻量承诺与专题表类型，注入后续章节 Prompt。

## 不变量

- 不硬编码任何单项目业主、系统、SLA 或人员事实。
- 不向公网模型或外部服务发送正文、Prompt、事实或资料。
- 缺失真实人名/证书号只能写 `[待人工补充]`，严禁模型脑补。
