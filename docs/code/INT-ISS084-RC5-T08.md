# INT-ISS084-RC5-T08 代码说明：问题读取热点及分阶段性能度量

- Issue：[ISSUE-084](../../issues/ISSUE-084.md)
- 交付：[交付记录](../delivery/INT-ISS084-RC5-T08.md)
- 验证：[离线记录](../testing/iss084-rc5-field-verification.md)

## 调用顺序及职责
本章问题定位使用请求内源行索引与唯一文本查询 memo；复查及企业已知事实集合在同一次读取复用，按实际块/原始选择区分；不跨请求缓存客户正文、不弱化授权。workspace/章节问题真实 GET 成功响应 Server-Timing 仅记录数值耗时。

## 实际变更入口
- `backend/bid-core/icg/domain/chapter_issues.py`
- `backend/bid-core/icg/api/chapter_versions.py`
- `backend/bid-core/icg/api/workflow.py`
- `tests/backend/bench_rc5_chapter_issues.py`

## 验证与限制
真实内存 HTTP 合成压力 701 段/300 要求/200 问题，5 次暖请求中位数 1188.51→90.88ms，重复已知数值提取 200→2、复查 200→1，结果 200 行一致；复跑中位 57.80ms，非生产承诺。8/8 确认权限/定位/缓存回归。
现有 scoped read 会在返回状态中重建会话；未切到可能破坏撤权复核的路径。完整 workspace、DB 和生成中的 health 实测 SLO 待现场。
