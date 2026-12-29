# BE-ISS084-RC5-T07 代码说明：偏离、追溯与正式产物

- Issue：[ISSUE-084](../../issues/ISSUE-084.md)
- 交付：[交付记录](../delivery/BE-ISS084-RC5-T07.md)
- 验证：[离线记录](../testing/iss084-rc5-field-verification.md)

## 调用顺序及职责
ResponseFinding 共享已提交正文、唯一有序小节、实际句/表格行、状态和源行、指纹；独立源坐标不按同名去重，资质/验收/驻场等不同对象不得混答。内部 trace 保留原列，追加偏离说明、状态、条款/任务 ID、版本/哈希、真实引用消费、源义务标识、对应外部表条款及范围。模型兜底仅建议，不能替换正式同源证据。表格缺口即使放行警告仍不能正式出图，组装后重新核对付款向量。

## 实际变更入口
- `backend/bid-core/icg/domain/response_finding.py`
- `backend/bid-core/icg/domain/deviation_renderer.py`
- `backend/bid-core/icg/domain/response_trace.py`
- `backend/bid-core/icg/domain/technical_volume.py`
- `backend/bid-core/icg/domain/evidence_gate.py`
- `backend/bid-core/icg/domain/export_service.py`

## 验证与限制
偏离/追溯重点 37/37（阶段）；原真实 localhost 正式合标偏离附件回归复现并修复精确字段句式。新增原句、物理身份、模型建议和正式门禁测试；最终测试见 QA。
Word 样式、真实评分可达性与人工重分页未现场复验；内部 trace 歧义显式待核，未声称全样本严格匹配。


2026-12-30 PR #93 评审收口：Devin Review：正式产物复用来源驱动付款核验，合法二/三季度等完整计划不误拒；未授权或不完整承诺仍按门禁拦截。 验证记录见 [RC5 验证](../testing/iss084-rc5-field-verification.md)，状态仍 in-review。

2026-12-30 PR #93 第二批评审修复：正式导出复核共享付款判断：同一表中重复 100% 行、缺漏节点、负数和错误比例仍阻断；正文支持的部分付款引用、独立复述及等价表示不误杀。 Claim/响应/正式门禁专项 54/54 通过，仍 in-review。详见 [RC5 离线验证](../testing/iss084-rc5-field-verification.md)。
