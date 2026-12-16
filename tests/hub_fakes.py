"""Hub 测试替身：一个**真的**本地 Arborist（uvicorn），不是 mock 传输层。

为什么不用 `httpx.MockTransport`：Hub 与 Arborist 之间唯一的耦合就是 HTTP，而真正的
坑全在线上形态里——`X-Arbor` 头缺了会得到 **403 纯文本**（解析成 JSON 会报一条与
403 无关的错）、动作端点回 **202 空体**（不能当 JSON 读）、对端慢到超时要能区分
「慢」与「没开」。用 mock 传输层等于把这些形态自己实现一遍，再测自己的实现。

夹具与 `tests/test_hub_service.py` 共用 `fixtures/platform/arbor-apps.json`——
那份 JSON 同时被 `arborist/tests/contract-fixture.test.ts` 读，谁改了形状都会两边红。
"""

from __future__ import annotations

import asyncio
import json
import socket
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORM_FIXTURES = REPO_ROOT / "fixtures" / "platform"


def arbor_payload() -> dict:
    """Arborist `/api/apps` 的契约夹具（真实 ListResult 形状）。"""
    return json.loads((PLATFORM_FIXTURES / "arbor-apps.json").read_text(encoding="utf-8"))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def closed_port_url() -> str:
    """一个**确定没人监听**的回环地址：拿一个端口立刻放掉。

    不用 `127.0.0.1:1` 这种硬编码：容器/特权环境下它可能真的有人在听，
    那时「连不上」的测试会以一条完全无关的失败暴露。
    """
    return f"http://127.0.0.1:{free_port()}"


class FakeArbor:
    """可切换故障模式的 Arborist 替身。`mode` 决定 `/api/apps` 的行为。"""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.mode = "ok"  # ok | malformed | http500 | slow | empty
        self.delay = 0.0
        self.base_url = ""
        self._payload = arbor_payload()
        # M4：client -> credential（明文，替身够用；真实 Arborist 只存 sha256）。
        self.pairings: dict[str, str] = {}

    # ---- 服务端 ---------------------------------------------------------------

    def build_app(self) -> FastAPI:
        app = FastAPI()

        @app.get("/api/apps")
        async def list_apps(request: Request):
            self._record(request)
            # 与真实 Arborist 一致：缺头一律 403，响应体是纯文本，不是 JSON。
            if request.headers.get("x-arbor") != "1":
                return PlainTextResponse("forbidden", status_code=403)
            if self.delay:
                await asyncio.sleep(self.delay)
            if self.mode == "malformed":
                return PlainTextResponse("<html>portal</html>", status_code=200)
            if self.mode == "http500":
                return PlainTextResponse("boom", status_code=500)
            if self.mode == "empty":
                return JSONResponse({})
            return JSONResponse(self._payload)

        @app.post("/api/pair")
        async def pair(request: Request):
            self._record(request)
            if request.headers.get("x-arbor") != "1":
                return PlainTextResponse("forbidden", status_code=403)
            try:
                body = await request.json()
            except Exception:  # noqa: BLE001
                return PlainTextResponse("invalid body", status_code=400)
            client = body.get("client") if isinstance(body, dict) else None
            credential = body.get("credential") if isinstance(body, dict) else None
            if (
                not isinstance(client, str)
                or not client
                or not isinstance(credential, str)
                or len(credential) < 32
            ):
                return PlainTextResponse("invalid pairing", status_code=400)
            existing = self.pairings.get(client)
            if existing is not None and existing != credential:
                return JSONResponse({"error": "already_paired"}, status_code=409)
            self.pairings[client] = credential
            return JSONResponse({"ok": True})

        @app.post("/api/unpair")
        async def unpair(request: Request):
            self._record(request)
            if request.headers.get("x-arbor") != "1":
                return PlainTextResponse("forbidden", status_code=403)
            if not self._pair_ok(request):
                return PlainTextResponse("unauthorized", status_code=401)
            client = request.headers.get("x-pair-client")
            assert client is not None
            self.pairings.pop(client, None)
            return JSONResponse({"ok": True})

        @app.post("/api/apps/{name}/{action}")
        async def app_action(name: str, action: str, request: Request):
            self._record(request)
            # 与真实 Arborist 一致：X-Arbor 是 CSRF 防线（403 纯文本）。
            if request.headers.get("x-arbor") != "1":
                return PlainTextResponse("forbidden", status_code=403)
            # M4：写动作还要求配对凭据；缺失/未配对/凭据错一律 401。
            if not self._pair_ok(request):
                return PlainTextResponse("unauthorized", status_code=401)
            if action not in {"open", "start", "stop"}:
                return PlainTextResponse("", status_code=404)
            known = {a["name"] for a in self._payload["apps"]}
            if name not in known:
                return PlainTextResponse("unknown app", status_code=404)
            # 真实端点回 202 且**空体**：客户端不能尝试解析 JSON。
            return PlainTextResponse("", status_code=202)

        return app

    def _pair_ok(self, request: Request) -> bool:
        client = request.headers.get("x-pair-client")
        credential = request.headers.get("x-pair-credential")
        return bool(
            isinstance(client, str)
            and isinstance(credential, str)
            and self.pairings.get(client) == credential
        )

    def _record(self, request: Request) -> None:
        self.requests.append(
            {
                "method": request.method,
                "path": request.url.path,
                "x_arbor": request.headers.get("x-arbor"),
                "x_pair_client": request.headers.get("x-pair-client"),
                "x_pair_credential_sent": bool(request.headers.get("x-pair-credential")),
            }
        )

    # ---- 断言辅助 -------------------------------------------------------------

    @property
    def hits(self) -> int:
        return len(self.requests)


@pytest.fixture
async def fake_arbor():
    """起一个真的 HTTP 服务；`fake_arbor.base_url` 就是它。"""
    arbor = FakeArbor()
    port = free_port()
    config = uvicorn.Config(
        arbor.build_app(), host="127.0.0.1", port=port, log_level="warning"
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.02)
    else:  # pragma: no cover - 起不来就是环境问题，别让后面每条都误判成「不可达」
        server.should_exit = True
        raise RuntimeError("fake Arborist 没能在 4s 内起来")

    arbor.base_url = f"http://127.0.0.1:{port}"
    try:
        yield arbor
    finally:
        server.should_exit = True
        await task
