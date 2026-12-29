# AI-ISS084-RC5-T04 代码说明：统一事实判定与 R30

- Issue：[ISSUE-084](../../issues/ISSUE-084.md)
- 交付：[交付记录](../delivery/AI-ISS084-RC5-T04.md)
- 验证：[离线记录](../testing/iss084-rc5-field-verification.md)

## 调用顺序及职责
新 claim_contracts 和 evaluate_generated_claims 生成原句、语义、源依据、位置与待核验判定；付款顺序向量及完整性与真实来源比对，重复正确计划单独处理；质保、频次、量值动作、工作日/自然时长、未核验能力和联系方式。R30 不按标题推定免扫，输出扫描计数/哈希和失败原因；付款错误正式门禁硬阻断，不能用占位替换抹去冲突证据。

## 实际变更入口
- `backend/bid-core/icg/domain/claim_contracts.py`
- `backend/bid-core/icg/domain/scope_rules.py`
- `backend/bid-core/icg/domain/technical_volume.py`

## 验证与限制
新增合成 Claim/R30 及真实本地 HTTP 阻断测试；初始既有 46 个 RC3/RC4/R30 重点回归通过，最终集成另见 QA。
语义判定仍需实际原文与模型复验，不能把空扫描或未接真实模型认定成功。


2026-12-30 PR #93 评审收口：Devin Review：付款完整计划依实际来源的事件种类、顺序、比例及合计 100% 判定，而非固定四季度。重复/漏项/错序/矛盾来源仍阻断。 验证记录见 [RC5 验证](../testing/iss084-rc5-field-verification.md)，状态仍 in-review。
