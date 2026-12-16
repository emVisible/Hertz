"""共享能力端点（M3）：`ai-text` v1。

线格式是**能力派发语义**——HTTP 永远 200，结果在 body 的 `status` 里
（ok / degraded / unavailable / error）。与 `/api/hub` 同一约定、同一理由：
调用方要的是机器可读的 reason 码，不是一段人类可读的状态码。

提供方是 **Hertz 内容应用**（它拥有 AI 底座与模型配置）；Hub 只做登记与展示，
不代理执行——Hub 是控制面，不是运行时（D-236 / D-239）。
"""

from __future__ import annotations

from fastapi import APIRouter, Body

from backend.ai.text import AiTextCapability
from backend.config import settings
from backend.factory.registry import ServiceRegistry

router = APIRouter(prefix="/capabilities", tags=["capabilities"])


def build_ai_text_capability() -> AiTextCapability:
    """按当前配置造适配器。每次请求现造：没有连接池要复用，改配置立即生效。"""
    return AiTextCapability(
        ServiceRegistry.get().ai,
        timeout_s=settings.ai_text_timeout_ms / 1000,
    )


@router.post("/ai-text")
async def ai_text(body: object = Body(...)) -> dict:
    """messages → text（内容无关）。五类故障各自一个 reason 码，不糊成布尔值。"""
    return await build_ai_text_capability().run(body)
