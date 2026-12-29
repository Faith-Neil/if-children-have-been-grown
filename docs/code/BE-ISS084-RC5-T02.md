# BE-ISS084-RC5-T02 代码说明：安全诊断与日志

- Issue：[ISSUE-084](../../issues/ISSUE-084.md)
- 交付：[交付记录](../delivery/BE-ISS084-RC5-T02.md)
- 验证：[离线记录](../testing/iss084-rc5-field-verification.md)

## 调用顺序及职责
HTTP/SSE 响应和浏览器异常诊断脱敏；原始 URI/异常正文不写 access/error 日志，保留 trace、模板和已知错误分类。模型接口避免回显请求凭据，跨分块凭据 fail-closed；目录拒绝将原始输出写入摘录，仅记录受控结构键及计数。

## 实际变更入口
- `backend/bid-core/icg/infra/safe_diagnostics.py`
- `backend/bid-core/icg/app/main.py`
- `backend/bid-core/icg/infra/openai_model.py`
- `backend/bid-core/icg/infra/model_fallback.py`
- `backend/bid-core/icg/domain/generation_orchestrator.py`
- `backend/bid-core/icg/domain/technical_volume_sessions.py`
- `backend/bid-core/icg/domain/check_orchestrator.py`
- `frontend/web/src/shared/api.ts`
- `frontend/web/src/status/job-progress-sse.ts`

## 验证与限制
安全后端定向 61 passed/1 skipped、助手流式及新 canary 24/24，前端定向 28/28、类型检查通过。
不声称已经查明现场令牌泄漏路径；真实凭据和现场日志未查看。
