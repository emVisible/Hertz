"""AI 底座的内容端口（M3 前置，D-238）。

`backend/ai` 是**通用 AI 适配器**：Provider Protocol、连接、密钥、角色路由。
它不是内容业务的一部分，所以 `backend/ai/**` 不许 import `backend.pipeline`
或 `backend.monoline`。内容专属的三件事通过这里的端口注入，由组合根
（`backend/factory/registry.py:ServiceRegistry.initialize`）接线：

| 端口 | 内容侧实现 | 未注入时的**中性**行为 |
|---|---|---|
| `insight_suffix` | `backend.pipeline.insights.ai_prompt_suffix` | 返回 `""`（等于没有洞察） |
| `tidy_title` | `backend.monoline.display_text.tidy` | 原样返回（不清洗） |
| `tts_providers` | `{"kokoro": KokoroProvider}`（monoline） | 只有内置 `edge_tts`；其余协议报错 |

未注入就是「没有这项内容增强」——不是偷偷退化，也不会从别处 import 一个实现出来。
判据：`tests/test_ai_layer_boundaries.py`（静态 AST + 运行时 import 阻断两道）。
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol


class TTSProvider(Protocol):
    """`TaskRouter.synthesize` 需要的 TTS 连接器形状（EdgeTTS / Kokoro 都结构性满足）。"""

    async def synthesize(self, text: str, voice: str = "", rate: str = "") -> bytes: ...

    async def aclose(self) -> None: ...


InsightSuffixProvider = Callable[[], Awaitable[str]]
TitleCleaner = Callable[[str], str]
TTSProviderFactory = Callable[[], TTSProvider]

#: 内容应用可注入的 TTS 协议 → provider 工厂。注册由组合根做，AI 层不 import 实现。
__all__ = ["InsightSuffixProvider", "TTSProvider", "TTSProviderFactory", "TitleCleaner"]
