# BE-ISS084-RC4-T02：状态、事实时效与正式递交安全代码说明

关联 [ISSUE-084](../../issues/ISSUE-084.md)、[交付](../delivery/BE-ISS084-RC4-T02.md)、[验证](../testing/iss084-rc4-t02-verification.md)。

## 入口与数据流

核心模块：generation_context / input_snapshot / technical_fact_sheet / generation_orchestrator / technical_volume_sessions / volume_finalize / check_orchestrator / export_service / evidence_gate。

方案确认绑定授权确认人、当前源与评分约束语义；人工事实单独刷新快照、让检查复核失效。逐节与终端写回核对生成时的源、手工事实、承诺及预期正文版本，拒绝并发旧写。正式定稿要求当前检查，评分清册缺项拒绝递交，409 含完整原句；R31 区分正常交付物与泄露。正式导出装配必要表单并复核实际渲染内容；人工放行绑定当前指纹。

## 局限

独立 PD 整合 73a43a1 并发事实变更及正式装配合成 HTTP 5/5，开发邻近工作流 79/79。真实持久化和模型未验证。

## 二轮审查补充

当前 warning 逐位置授权与装配的严格源映射；写作快照统一、手工响应意图触发重确认。 见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。

第三轮评审：只读历史写作快照兼容，正式产物仅证明同一位置与原承诺语境的许可，配对单星装饰可规范化。 [验证记录](../testing/iss084-rc4-review-repair-verification.md)。
