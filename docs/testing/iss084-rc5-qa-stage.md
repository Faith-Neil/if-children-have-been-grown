# RC5 独立 QA 阶段记录

main@88c0a08 起步，完成合成回归与实际 localhost HTTP/浏览器验证。多工作包并行导致早期全量启动快照尚在变化，不能计为最终同一提交 CI。

| 卡ID | 结论 | 证据 | 是否建议 PM done |
|---|---|---|---|
| T01/T02 | 阶段通过 | 前端最终 857/857、lint；旧基线真实浏览器红灯及新版本精确草稿、位置、列表/表格；安全 canary | 否 |
| T03～T05 | 阶段部分通过 | 首轮受影响 163 passed/4 failed（真实旧全局事实误判）；修复后相关 19/19＋事实改动阻断，实际新旧合成 API；最终独立受影响后端 171/171 PASS | 否 |
| T06～T08 | 阶段部分通过 | RAG 状态、同源响应、正式阻断与本地性能定向通过；OpenAPI 及治理通过 | 否 |
| T09 | 未完成 | 真实 localhost session 15/15、HTTP error/idempotency 50/50、T06 exit 0；全量后端/完整 E2E/CI/MySQL/现场四样本未完成 | 否 |

先前完整浏览器阶段 59 passed/1 failed/1 skipped/5 did not run；旧 topic 测试与双锚点新需求冲突。最后使用独立、真实可追溯的无显性编号合成 PDF（保留原 locator PDF），按真实矩阵操作排除纯标题候选；最终独立完整 ISS064 串行用例 7/7 PASS，原 skeleton/mount/标题/SLA/门禁断言全部保留，未降低生产门禁。真实 RAGFlow/Qwen、生产 MySQL/Word/WPS 与现场样本未授权运行。

最终冻结候选：171/171 定向后端；857/857 前端＋最终 lint/build；ISS064 Chromium 7/7；HTTP 15/15、50/50；T06 exit 0；OpenAPI、治理通过。早期并行六分片（多个加载时点）合计 2898 passed / 4 failed / 58 skipped，4 个己定位失败均由最终 171/171 复测覆盖。完整最终提交串行 CI 仍待 GitHub；早期串行已中止避免混淆。此阶段独立 QA 建议候选进入评审，不建议 PM done，也不建议发布。
