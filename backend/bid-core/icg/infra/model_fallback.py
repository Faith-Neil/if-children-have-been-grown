# 为什么有这个文件：主模型失败时改用备用模型（PRD v1.8 §6.4 任务与模型表“备用”列、§6.5 路由与降级规则 2、3；
# 字典 llm_model.fallback_model_id；APP-M2-T177）。
# 它解决什么问题：
# 1. 只在健康类失败（超时、连接失败、5xx、限流 429）时降级；参数错误等 4xx 直接报错，不换模型掩盖问题；
# 2. 降级后告诉调用方实际用了哪个模型、为什么换，页面显示“已使用备用模型 X”，记录里存实际模型；
# 3. 已经流式输出了一部分再失败时，先通知调用方清空这一条的预览，再从备用模型重新输出；
# 4. 用户停止（ModelCancelled）不降级；备用模型是否合规（本地/敏感项目）由组装备用模型的一方事先核对；
# 5. WithFallback 把主备模型包成一个模型：章节生成、写作方案、改写、问答等所有调用 suggest() 的任务都自动降级（APP-M2-T040），
#    最近一次实际用的模型记在 last_call，供任务记录。

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Callable

from .openai_model import ModelCallProfile, ModelCancelled, RetryableModelError, call_with_profile


@dataclass(frozen=True)
class ModelCall:
    text: str
    model: str
    is_local: bool
    is_fallback: bool
    fallback_reason: str = ""


def model_name(provider: Any) -> str:
    return (getattr(provider, "display_name", "") or getattr(provider, "model", "") or getattr(provider, "name", "")
            or "模型")


def degradable(error: BaseException) -> bool:
    """健康类失败：本身或其原因是 RetryableModelError（重试耗尽后包成 ModelCallError）。"""
    if isinstance(error, ModelCancelled):
        return False
    return isinstance(error, RetryableModelError) or isinstance(error.__cause__, RetryableModelError)


def _reason(error: BaseException) -> str:
    cause = error.__cause__ if isinstance(error.__cause__, RetryableModelError) else error
    text = str(cause) or type(cause).__name__
    if text == "timeout" or text.startswith("timeout:"):
        return "主模型超时"
    if text == "transport" or text.startswith("transport:"):
        return "主模型连接失败"
    if text.startswith("HTTP 429"):
        return "主模型限流"
    if text == "empty stream":
        return "主模型没有返回内容（多为额度用完或限流）"
    status = re.fullmatch(r"HTTP (\d{3})", text)
    return f"主模型暂时不可用（HTTP {status.group(1)}）" if status else "主模型暂时不可用"


def failure_text(error: BaseException) -> str:
    """写法失败时给用户看的原因：健康类失败说明是超时、连接、限流还是没返回内容，其他写明上游返回。"""
    if degradable(error):
        return _reason(error).replace("主模型", "模型")
    # Non-health errors are not supplied verbatim by third-party providers:
    # arbitrary exception messages can contain headers or copied request data.
    text = str(error)
    if re.fullmatch(r"(?:HTTP \d{3}|upstream error(?: -?\d{1,6}| unknown)?(?:: configured model doesn't exist)?|malformed JSON|missing assistant content|"
                    r"upstream response contains credential|openai-compatible stream broke after partial output|"
                    r"本地部署已打开，公网地址不会接收正文。)", text):
        return text
    return f"模型调用失败（{type(error).__name__}）"


def call_model(provider: Any, system: str, user: str, *, on_delta: Callable[[str], None] | None = None,
               on_reset: Callable[[str, str], None] | None = None, cancel: Any = None,
               profile: ModelCallProfile | None = None) -> ModelCall:
    """调用主模型；健康类失败且配置了 provider.fallback 时改用备用模型。on_reset(备用模型名, 原因) 在切换时调用。
    调用方传入 on_delta 且当前模型有 stream_suggest 时逐段输出，不看 stream_enabled。"""
    chain = [getattr(provider, "primary", provider)]
    fallback = getattr(provider, "fallback", None)
    if fallback is not None:
        chain.append(fallback)
    reason = ""
    for index, current in enumerate(chain):
        streaming = on_delta is not None and callable(getattr(current, "stream_suggest", None))
        try:
            if streaming:
                text = call_with_profile(
                    current.stream_suggest, system, user, on_delta=on_delta, cancel=cancel, profile=profile,
                )
            else:
                text = call_with_profile(current.suggest, system, user, profile=profile)
                if cancel is not None and cancel.is_set():
                    raise ModelCancelled("cancelled")
        except Exception as error:
            if index + 1 < len(chain) and degradable(error):
                reason = _reason(error)
                if on_reset is not None:
                    on_reset(model_name(chain[index + 1]), reason)
                continue
            raise
        return ModelCall(text if isinstance(text, str) else str(text), model_name(current),
                         bool(getattr(current, "is_local", False)), index > 0, reason)
    raise RuntimeError("unreachable")


class WithFallback:
    """主模型 + 备用模型。属性（model、is_local、is_real_model、stream_enabled…）取主模型的；suggest 失败时按规则降级。"""

    def __init__(self, primary: Any, fallback: Any):
        self.primary = primary
        self.fallback = fallback
        self.last_call: ModelCall | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.primary, name)

    def suggest(self, instruction: str, content: str, *, profile: ModelCallProfile | None = None) -> str:
        self.last_call = call_model(self, instruction, content, profile=profile)
        return self.last_call.text
