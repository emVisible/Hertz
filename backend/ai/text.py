"""共享能力 `ai-text` v1 的契约与适配器（M3，D-239）。

只做一件事：把「一组对话消息」变成「一段文本」——**与内容无关**。
内容专用提示词（评分 / 标题 / 脚本 / 人设 / 洞察）不在这里，也不跨过这条边界；
成本归因仍记在 Hertz 自己的 `ai_calls`（`caller="capability:ai-text"`）。

线格式遵循平台的四态能力结果（spec §4.3）：HTTP 200 + body.status。
五类故障各自有稳定 reason 码，**不许**糊成一个布尔值（spec §7 M3 验收）：
未配置 / 超时 / 凭据错误 / 契约不兼容 / 业务执行失败。

本模块在 `backend/ai/` 内，所以同样受 D-238 的依赖禁令约束：不 import
Pipeline / Monoline（`tests/test_ai_layer_boundaries.py` 会扫到它）。
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Protocol

from backend.ai.types import (
    ChatMessage,
    ProviderCredentialError,
    ProviderNotConfiguredError,
    TextGeneration,
)

logger = logging.getLogger(__name__)

CAPABILITY_ID = "ai-text"
#: 能力自身的契约版本（spec §4.5：每个 capability 单独版本化）。
CAPABILITY_VERSION = 1

R_NOT_CONFIGURED = "ai_text_not_configured"
R_TIMEOUT = "ai_text_timeout"
R_CREDENTIAL_REJECTED = "ai_text_credential_rejected"
R_CONTRACT_INCOMPATIBLE = "ai_text_contract_incompatible"
R_EXECUTION_FAILED = "ai_text_execution_failed"
R_INVALID_REQUEST = "ai_text_invalid_request"

#: 全部 reason 码（判据用它做覆盖对照；新增码别忘了同步 SDK 的常量）。
REASON_CODES = frozenset(
    {
        R_NOT_CONFIGURED,
        R_TIMEOUT,
        R_CREDENTIAL_REJECTED,
        R_CONTRACT_INCOMPATIBLE,
        R_EXECUTION_FAILED,
        R_INVALID_REQUEST,
    }
)

_ALLOWED_ROLES = frozenset({"system", "user", "assistant"})
_MAX_MESSAGES = 32
_MAX_MESSAGE_CHARS = 8_000
_MAX_TOTAL_CHARS = 32_000
_DEFAULT_TEMPERATURE = 0.7
_DEFAULT_MAX_TOKENS = 1_024
_MAX_TOKENS_LIMIT = 4_096
_DETAIL_LIMIT = 160

#: 错误 detail 进的是跨进程响应——宁可少给人看，也不能把密钥带出去（spec §5.3.7）。
_SECRET_PATTERNS = (
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?i)(?:api[_-]?key|token|secret)\s*[=:]\s*[^\s,;\"']+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{6,}\b"),
    re.compile(r"(?i)://[^/\s:@]+:[^/\s@]+@"),
)


class TextGenerationRouter(Protocol):
    """适配器只需要 TaskRouter 的一个方法（结构化类型，便于单测替身）。"""

    async def generate_text(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        task_id: str | None = None,
    ) -> TextGeneration: ...


@dataclass(frozen=True)
class _ParsedRequest:
    messages: list[ChatMessage]
    temperature: float
    max_tokens: int


def _wire(
    status: str,
    *,
    value: dict | None = None,
    reason: str | None = None,
    detail: str | None = None,
) -> dict:
    """线格式：只带有的字段（与 `CapabilityResult.to_dict` 同一约定）。"""
    out: dict = {"status": status}
    if value is not None:
        out["value"] = value
    if reason is not None:
        out["reason"] = reason
    if detail is not None:
        out["detail"] = detail
    return out


def redact_detail(exc: BaseException) -> str:
    """把异常压成一行安全 detail：抹掉密钥/凭据形状，截断。"""
    text = f"{type(exc).__name__}: {exc}"
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("<redacted>", text)
    text = " ".join(text.split())
    return text if len(text) <= _DETAIL_LIMIT else text[: _DETAIL_LIMIT - 1] + "…"


def _invalid(detail: str) -> dict:
    return _wire("error", reason=R_INVALID_REQUEST, detail=detail)


def _parse_request(body: object) -> tuple[_ParsedRequest | None, dict | None]:
    """形状校验。**不信任**调用方：长度、条数、范围全部有上限。

    契约版本走与 manifest 相同的协商原则：更旧仍可读、更新则拒绝、缺/非正整数拒绝。
    """
    if not isinstance(body, dict):
        return None, _invalid("请求体必须是 JSON 对象")

    contract = body.get("contract")
    if isinstance(contract, bool) or not isinstance(contract, int) or contract < 1:
        return None, _wire(
            "error",
            reason=R_CONTRACT_INCOMPATIBLE,
            detail="contract 必须是从 1 开始的整数",
        )
    if contract > CAPABILITY_VERSION:
        return None, _wire(
            "error",
            reason=R_CONTRACT_INCOMPATIBLE,
            detail=f"契约版本 {contract} 高于提供方支持的 {CAPABILITY_VERSION}",
        )

    raw_messages = body.get("messages")
    if not isinstance(raw_messages, list) or not raw_messages:
        return None, _invalid("messages 必须是非空数组")
    if len(raw_messages) > _MAX_MESSAGES:
        return None, _invalid(f"messages 最多 {_MAX_MESSAGES} 条")

    messages: list[ChatMessage] = []
    total_chars = 0
    for i, item in enumerate(raw_messages):
        if not isinstance(item, dict):
            return None, _invalid(f"messages[{i}] 必须是对象")
        role = item.get("role")
        content = item.get("content")
        if role not in _ALLOWED_ROLES:
            return None, _invalid(f"messages[{i}].role 只接受 system/user/assistant")
        if not isinstance(content, str) or not content.strip():
            return None, _invalid(f"messages[{i}].content 必须是非空字符串")
        if len(content) > _MAX_MESSAGE_CHARS:
            return None, _invalid(f"messages[{i}].content 超过 {_MAX_MESSAGE_CHARS} 字符")
        total_chars += len(content)
        if total_chars > _MAX_TOTAL_CHARS:
            return None, _invalid(f"messages 总长度超过 {_MAX_TOTAL_CHARS} 字符")
        messages.append(ChatMessage(role=role, content=content))

    temperature = body.get("temperature", _DEFAULT_TEMPERATURE)
    if (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not (0.0 <= float(temperature) <= 2.0)
    ):
        return None, _invalid("temperature 必须在 0..2 之间")

    max_tokens = body.get("max_tokens", _DEFAULT_MAX_TOKENS)
    if (
        isinstance(max_tokens, bool)
        or not isinstance(max_tokens, int)
        or not (1 <= max_tokens <= _MAX_TOKENS_LIMIT)
    ):
        return None, _invalid(f"max_tokens 必须是 1..{_MAX_TOKENS_LIMIT} 的整数")

    return (
        _ParsedRequest(
            messages=messages,
            temperature=float(temperature),
            max_tokens=max_tokens,
        ),
        None,
    )


class AiTextCapability:
    """把 `TaskRouter.generate_text` 包成四态能力结果。

    永不向外抛异常：超时/未配置/凭据/执行失败都是**结果**的一种（spec §4.3）。
    """

    def __init__(self, router: TextGenerationRouter | None, *, timeout_s: float = 30.0) -> None:
        self._router = router
        self._timeout_s = max(0.001, float(timeout_s))

    async def run(self, body: object) -> dict:
        parsed, error = _parse_request(body)
        if error is not None:
            return error
        assert parsed is not None

        if self._router is None:
            return _wire("unavailable", reason=R_NOT_CONFIGURED, detail="未配置 AI 模型")

        try:
            generation: TextGeneration = await asyncio.wait_for(
                self._router.generate_text(
                    parsed.messages,
                    temperature=parsed.temperature,
                    max_tokens=parsed.max_tokens,
                ),
                timeout=self._timeout_s,
            )
        except TimeoutError:
            return _wire(
                "error",
                reason=R_TIMEOUT,
                detail=f"超过 {int(self._timeout_s * 1000)}ms 未返回",
            )
        except ProviderNotConfiguredError:
            return _wire(
                "unavailable",
                reason=R_NOT_CONFIGURED,
                detail="未配置可用的主模型",
            )
        except ProviderCredentialError as exc:
            return _wire(
                "error",
                reason=R_CREDENTIAL_REJECTED,
                detail=redact_detail(exc),
            )
        except Exception as exc:  # noqa: BLE001 — 永远回结果，不向端点抛
            logger.warning("ai-text capability failed: %s", type(exc).__name__)
            return _wire(
                "error",
                reason=R_EXECUTION_FAILED,
                detail=redact_detail(exc),
            )

        if not generation.text.strip():
            return _wire("error", reason=R_EXECUTION_FAILED, detail="模型返回了空文本")

        value: dict = {"text": generation.text}
        if generation.provider:
            value["provider"] = generation.provider
        if generation.model:
            value["model"] = generation.model
        return _wire("ok", value=value)
