# FE-ISS075-T02 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | FE-ISS075-T02 |
| 状态建议 | in-review |
| 关联 Issue | [ISSUE-075](../../issues/ISSUE-075.md) |
| 代码说明 | [../code/FE-ISS075-T02.md](../code/FE-ISS075-T02.md) |
| 验证记录 | [ISSUE-075 验证记录](../testing/iss075-parser-snapshot-extract-model-2026-12-06.md) |

## 实际完成

上传历史标书或资料文件时，前端不再只有按钮 loading：文件一经选择，文档表立即插入“上传中”占位行，并说明正在执行上传与预处理。后端完成脱敏/预处理、RAGFlow 建档并触发解析后，占位行移除并刷新为真实文档；失败也会移除占位行并走原有错误上报。多文件选择时每个文件有独立占位。

## 边界

上传接口仍是同步契约，浏览器仍需等待后端脱敏、预处理和 RAGFlow 建档完成；本次解决的是可感知反馈，不把大文件预处理伪造成已完成。脱敏、类型校验和解析链路均未绕过。

## 生产发布

2026-12-06 已发布 `icg-app:210af01`（image id `sha256:8c94cb4011a8` 前缀镜像层），`/health` 返回 production/mysql/healthy，容器日志尾部无 error/exception/traceback；前端产物中已核验包含“上传与预处理中”。回滚容器保留为 `icg-app-pre-210af01-20261206163856`。
