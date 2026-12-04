为什么有这个文件：登记历史标书 Word 原生快速解析与 RAGFlow 摄入并发热修。

# ISSUE-074：历史标书 Word 原生快速解析与摄入并发

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-074 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-progress |
| 登记日期 | 2026-12-04 |
| 最后更新日期 | 2026-12-04 |
| revision | word-native-fastparse-r1 |
| 关联 Task | BE-ISS074-T01 |
| 关联 PR | 未创建 |
| 本地验收 | 待补充 |
| 合入 | 未合入 |
| 发布 | 热修发布待记录 |

## 现象与决定

用户确认不需要 DOCX 转 PDF 对照实验，要求 .doc/.docx 直接原生快速解析，并在合理范围内利用 CPU 支撑一次上传 5～10 个约 10MB Word 文件。

## 实施

1. ICG 上传与数据集重建路径不再把 .doc/.docx 预转 PDF，直接按 Word 原生类型上传 RAGFlow。
2. RAGFlow 4 核 VM 从 1 个 ingestor 调整为 3 个 ingestor，保留系统、MySQL、Infinity 余量。

## 验收

- `tests/backend/test_kb_admin.py` 定向通过。
- 生产镜像发布并健康检查通过。
- RAGFlow 容器内可见 3 个 ingestor 进程。

## 六份基线 impact 与同步表

| 基线 | impact | 同步状态 |
|---|---|---|
| PRD | 无影响：不改变产品范围，只调整解析性能策略 | 已核对 |
| ROADMAP | 无影响 | 已核对 |
| ARCHITECTURE | 有影响：Word 原生快路径替代默认 PDF 预转换 | 待补 |
| TASK_BOARD | 有影响 | 待补 |
| PROJECT_STATUS | 有影响 | 待补 |
| DOCUMENT_INDEX | 有影响 | 待补 |

## 处理记录

| 日期 | 状态 | 记录 |
|---|---|---|
| 2026-12-04 | in-progress | 用户拍板直接原生解析，开始热修 |
