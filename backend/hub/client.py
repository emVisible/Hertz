"""Arborist 本地 API 的最小只读客户端。

三条硬规则，每条都有判据（`tests/test_hub_client.py`）——它们不是风格偏好：

1. **只连回环地址。** 非回环配置在**发出请求之前**就拒绝（`arborist_not_loopback`）。
   这个端点能列出本机所有应用并派发打开动作，把它指向任意主机就是把控制面交出去
   （spec §5.3.1）。
2. **一次调用只发一次请求，不重试。** Hub 的职责是「显示不可用」，不是替对端兜底；
   重试风暴会让「Arborist 没开」这个正常状态变成一个自己制造的高负载（spec §7 M4）。
3. **不抛异常给调用方。** 所有失败都收敛成 `CapabilityResult`，Hub 页面照常渲染，
   内容业务一行代码都不受影响（spec §7 M1 验收）。
"""

from __future__ import annotations

import httpx

from backend.hub.contract import (
    R_APP_UNKNOWN,
    R_ARBORIST_FORBIDDEN,
    R_ARBORIST_HTTP_ERROR,
    R_ARBORIST_MALFORMED,
    R_ARBORIST_NOT_LOOPBACK,
    R_ARBORIST_TIMEOUT,
    R_ARBORIST_UNREACHABLE,
    R_PAIRING_INVALID,
    CapabilityResult,
)
from backend.infrastructure.net import client_kwargs, is_loopback_url

#: Arborist 的 CSRF 防线要求每个 /api/* 请求带这个头（`arborist/src/main/core/httpapi.ts`）。
#: 少了它一律 403——而且 403 的**响应体是纯文本**，解析成 JSON 会得到一条无关的错。
ARBOR_HEADERS = {"X-Arbor": "1"}


class ArboristClient:
    """`GET /api/apps` 与 `POST /api/apps/{name}/{action}` 的薄封装。"""

    def __init__(
        self,
        base_url: str,
        timeout_s: float = 1.2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = (base_url or "").rstrip("/")
        self._timeout_s = timeout_s
        # 测试注入点：真实运行走默认传输层；测试注入 ASGI/桩传输层。
        self._transport = transport

    @property
    def base_url(self) -> str:
        return self._base_url

    # ---- 公开能力 ---------------------------------------------------------------

    async def fetch_apps(self) -> CapabilityResult:
        """读注册表快照。返回 `value` = Arborist 原始 ListResult（未做业务映射）。"""
        return await self._send("GET", "/api/apps")

    async def dispatch(
        self,
        name: str,
        action: str,
        *,
        credential: str | None = None,
        client_name: str = "hertz",
    ) -> CapabilityResult:
        """派发一个动作。只做传输，不做 allowlist 判断（那是 service 的职责）。

        配对凭据走独立请求头（``X-Pair-Client`` / ``X-Pair-Credential``），
        不再把固定头 ``X-Arbor`` 当身份（spec §5.3.2）。
        """
        return await self._send(
            "POST",
            f"/api/apps/{name}/{action}",
            credential=credential,
            client_name=client_name,
        )

    async def pair(self, credential: str, client_name: str = "hertz") -> CapabilityResult:
        """把随机凭据登记到对端（首次配对）。只发请求，不落本地文件。"""
        return await self._send(
            "POST",
            "/api/pair",
            json_body={"client": client_name, "credential": credential},
        )

    async def unpair(self, credential: str, client_name: str = "hertz") -> CapabilityResult:
        """让对端删掉这把凭据（撤销配对）。对端凭据不对会回 401 → pairing_invalid。"""
        return await self._send(
            "POST",
            "/api/unpair",
            credential=credential,
            client_name=client_name,
        )

    # ---- 内部 -------------------------------------------------------------------

    def _guard(self) -> CapabilityResult | None:
        """配置层面的拒绝：在发请求前就失败，别让一次误配变成一次外呼。"""
        if not self._base_url:
            return CapabilityResult.error(
                R_ARBORIST_NOT_LOOPBACK, "hub_arborist_url 未配置"
            )
        if not is_loopback_url(self._base_url):
            # 复用 infrastructure.net 的判定而不是字符串前缀：`127.0.0.1.evil.com`
            # 这类域名必须判成外部（那一课记在 is_loopback_url 的 docstring 里）。
            return CapabilityResult.error(
                R_ARBORIST_NOT_LOOPBACK, "Arborist 只能通过回环地址访问"
            )
        return None

    async def _send(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        credential: str | None = None,
        client_name: str = "hertz",
    ) -> CapabilityResult:
        blocked = self._guard()
        if blocked is not None:
            return blocked

        headers = dict(ARBOR_HEADERS)
        if credential:
            headers["X-Pair-Client"] = client_name
            headers["X-Pair-Credential"] = credential

        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                headers=headers,
                timeout=self._timeout_s,
                # 回环必须绕开系统代理：开着 Clash 时 httpx 会把 127.0.0.1 塞进代理，
                # 代理回 502 —— 症状是「Arborist 明明在跑，Hub 说不可达」。
                # 这个判断**只能**走唯一作者 client_kwargs()，不许自己再判一次
                # （tests/test_proxy_authority.py 连字面量都不许出现，注释也算）。
                transport=self._transport,
                follow_redirects=False,
                **client_kwargs(self._base_url),
            ) as client:
                if json_body is not None:
                    response = await client.request(method, path, json=json_body)
                else:
                    response = await client.request(method, path)
        except httpx.TimeoutException as exc:
            return CapabilityResult.unavailable(R_ARBORIST_TIMEOUT, type(exc).__name__)
        except httpx.HTTPError as exc:
            # 连接被拒 / DNS / 传输层故障：对端没在跑。这是**正常**状态，不是异常。
            return CapabilityResult.unavailable(
                R_ARBORIST_UNREACHABLE, type(exc).__name__
            )

        return self._interpret(response, method)

    def _interpret(self, response: httpx.Response, method: str) -> CapabilityResult:
        code = response.status_code
        if code == 401:
            # 对端不认这把配对凭据（未配对 / 被撤销 / 凭据错）。与「对端拒绝我们的
            # 固定头」不同：这是授权层的失败，路由会把它转成 HTTP 401（D-240）。
            return CapabilityResult.error(R_PAIRING_INVALID, "HTTP 401")
        if code == 403:
            # 对端活着，是我们没过它的 CSRF 防线——问题在 Hub 侧，别报成「不可达」。
            return CapabilityResult.error(R_ARBORIST_FORBIDDEN, "HTTP 403")
        if code == 404:
            return CapabilityResult.error(R_APP_UNKNOWN, "HTTP 404")
        if code >= 400:
            return CapabilityResult.error(R_ARBORIST_HTTP_ERROR, f"HTTP {code}")
        if method == "POST":
            # Arborist 的动作端点回 202 空体，没有可解析的内容。
            return CapabilityResult.ok({})
        try:
            payload = response.json()
        except ValueError:
            return CapabilityResult.error(R_ARBORIST_MALFORMED, "响应不是 JSON")
        if not isinstance(payload, dict):
            return CapabilityResult.error(R_ARBORIST_MALFORMED, "响应顶层不是对象")
        return CapabilityResult.ok(payload)
