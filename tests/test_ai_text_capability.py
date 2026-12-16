"""共享能力 `ai-text` v1 的判据（M3，D-239）。

规格 M3 验收里真正可判的三条：

1. 适配器与内容无关——不拼人设、不加洞察、不清洗；调用方给什么消息就送什么消息；
2. 未配置 / 超时 / 凭据错误 / 契约不兼容 / 业务执行失败**五类结果**各自一个
   `(status, reason)`，不许糊成一个布尔值；
3. 密钥不进响应/日志——异常串里带着 key 时 detail 必须脱敏。

线格式夹具 `fixtures/platform/ai-text-examples.json` 同时被 SDK 的 vitest 读，
所以两侧对 status/reason/value 的形状不会各写各的。
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import httpx
import pytest

from backend.ai.router import TaskRouter
from backend.ai.text import (
    CAPABILITY_VERSION,
    R_CONTRACT_INCOMPATIBLE,
    R_CREDENTIAL_REJECTED,
    R_EXECUTION_FAILED,
    R_INVALID_REQUEST,
    R_NOT_CONFIGURED,
    R_TIMEOUT,
    REASON_CODES,
    AiTextCapability,
    redact_detail,
)
from backend.ai.types import (
    ChatMessage,
    ProviderCredentialError,
    ProviderNotConfiguredError,
    TextGeneration,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads(
    (ROOT / "fixtures" / "platform" / "ai-text-examples.json").read_text(encoding="utf-8")
)
OK_REQUEST = FIXTURE["request"]


class RecordingRouter:
    """记录被调用的参数；证明适配器原样转发、不偷加内容提示。"""

    def __init__(self, generation: TextGeneration | None = None) -> None:
        self.calls: list[dict] = []
        self._generation = generation or TextGeneration(
            text=FIXTURE["responses"]["ok"]["value"]["text"],
            provider="deepseek",
            model="deepseek-chat",
        )

    async def generate_text(self, messages, *, temperature=0.7, max_tokens=1024, task_id=None):
        self.calls.append(
            {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        )
        return self._generation


class RaisingRouter:
    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    async def generate_text(self, messages, **kwargs):
        raise self.exc


class SlowRouter:
    async def generate_text(self, messages, **kwargs):
        await asyncio.sleep(0.5)
        return TextGeneration(text="too late")


@pytest.mark.asyncio
async def test_ok_matches_shared_fixture_and_forwards_messages_untouched() -> None:
    router = RecordingRouter()
    capability = AiTextCapability(router, timeout_s=1.0)

    result = await capability.run(OK_REQUEST)

    assert result == FIXTURE["responses"]["ok"]
    assert len(router.calls) == 1
    sent = router.calls[0]
    assert sent["temperature"] == 0.2
    assert sent["max_tokens"] == 128
    # 逐条原样：内容无关 = 不追加任何内容侧的 system prompt / 人设 / 洞察后缀
    assert [(m.role, m.content) for m in sent["messages"]] == [
        (m["role"], m["content"]) for m in OK_REQUEST["messages"]
    ]


@pytest.mark.asyncio
async def test_five_failure_classes_are_distinct_results() -> None:
    """五类故障各自一个 (status, reason)，且与共享夹具逐字一致。"""
    timeout_cap = AiTextCapability(SlowRouter(), timeout_s=0.02)
    cases = {
        "not_configured": (
            AiTextCapability(RaisingRouter(ProviderNotConfiguredError("none")), timeout_s=1.0),
            OK_REQUEST,
        ),
        "timeout": (timeout_cap, OK_REQUEST),
        "credential_rejected": (
            AiTextCapability(
                RaisingRouter(ProviderCredentialError("HTTP 401")), timeout_s=1.0
            ),
            OK_REQUEST,
        ),
        "contract_incompatible": (
            AiTextCapability(RecordingRouter(), timeout_s=1.0),
            {**OK_REQUEST, "contract": CAPABILITY_VERSION + 1},
        ),
        "execution_failed": (
            AiTextCapability(RaisingRouter(RuntimeError("upstream exploded")), timeout_s=1.0),
            OK_REQUEST,
        ),
    }

    pairs: set[tuple[str, str]] = set()
    for name, (capability, request) in cases.items():
        result = await capability.run(request)
        expected = FIXTURE["responses"][name]
        assert result["status"] == expected["status"], name
        assert result["reason"] == expected["reason"], name
        pairs.add((result["status"], result["reason"]))
        # detail 可以多带，但线格式的稳定字段不能少也不能改
        assert {k: v for k, v in result.items() if k != "detail"} == expected

    assert len(pairs) == 5, "五类故障被合并了"


@pytest.mark.asyncio
async def test_timeout_is_enforced_not_just_reported() -> None:
    """没有 wait_for 的话要等满 500ms 才会走到执行结果——这里必须提前返回。"""
    capability = AiTextCapability(SlowRouter(), timeout_s=0.05)

    started = time.perf_counter()
    result = await capability.run(OK_REQUEST)
    elapsed = time.perf_counter() - started

    assert result["reason"] == R_TIMEOUT
    assert elapsed < 0.3


@pytest.mark.asyncio
async def test_router_none_reports_unavailable_without_raising() -> None:
    result = await AiTextCapability(None).run(OK_REQUEST)

    assert result["status"] == "unavailable"
    assert result["reason"] == R_NOT_CONFIGURED


@pytest.mark.asyncio
async def test_empty_model_output_is_an_execution_failure() -> None:
    capability = AiTextCapability(RecordingRouter(TextGeneration(text="   \n")))

    result = await capability.run(OK_REQUEST)

    assert result["status"] == "error"
    assert result["reason"] == R_EXECUTION_FAILED


@pytest.mark.asyncio
async def test_unknown_contract_and_bad_shapes_never_call_the_model() -> None:
    router = RecordingRouter()
    capability = AiTextCapability(router, timeout_s=1.0)

    for bad_contract in (None, 0, -1, "1", 1.5, True):
        result = await capability.run({**OK_REQUEST, "contract": bad_contract})
        assert result["reason"] == R_CONTRACT_INCOMPATIBLE
    assert (await capability.run({}))["reason"] == R_CONTRACT_INCOMPATIBLE

    invalid_bodies = [
        None,
        [],
        "string",
        {**OK_REQUEST, "messages": []},
        {**OK_REQUEST, "messages": "not-a-list"},
        {**OK_REQUEST, "messages": [{"role": "user", "content": "x"}] * 40},
        {**OK_REQUEST, "messages": [{"role": "tool", "content": "x"}]},
        {**OK_REQUEST, "messages": [{"role": "user", "content": ""}]},
        {**OK_REQUEST, "messages": [{"role": "user", "content": 123}]},
        {**OK_REQUEST, "messages": [{"role": "user", "content": "x" * 8001}]},
        {**OK_REQUEST, "temperature": 3},
        {**OK_REQUEST, "temperature": True},
        {**OK_REQUEST, "temperature": "hot"},
        {**OK_REQUEST, "max_tokens": 0},
        {**OK_REQUEST, "max_tokens": 4097},
        {**OK_REQUEST, "max_tokens": 1.5},
        {**OK_REQUEST, "max_tokens": True},
    ]
    for body in invalid_bodies:
        result = await capability.run(body)
        assert result["status"] == "error", body
        assert result["reason"] == R_INVALID_REQUEST, body

    assert router.calls == [], "坏请求不许消耗模型调用"


@pytest.mark.asyncio
async def test_error_details_never_leak_keys() -> None:
    secrets = [
        "sk-live-1234567890abcdef",
        "sk-ant-zzzzzzzzzz",
        "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
        "api_key=hunter2",
    ]
    for secret in secrets:
        exc = ProviderCredentialError(f"rejected credential {secret} at https://u:p@host/v1")
        result = await AiTextCapability(RaisingRouter(exc), timeout_s=1.0).run(OK_REQUEST)

        blob = json.dumps(result, ensure_ascii=False)
        assert secret not in blob
        assert "hunter2" not in blob
        assert "u:p" not in blob
        assert "<redacted>" in blob

    # 普通执行失败同样要脱敏（异常串里可能碰巧带着 base_url 的凭据）
    result = await AiTextCapability(
        RaisingRouter(RuntimeError("boom sk-verysecret123456 token=abc123")), timeout_s=1.0
    ).run(OK_REQUEST)
    assert "sk-verysecret123456" not in json.dumps(result)
    assert "abc123" not in json.dumps(result)


def test_every_reason_constant_is_in_the_vocabulary() -> None:
    constants = {
        R_NOT_CONFIGURED,
        R_TIMEOUT,
        R_CREDENTIAL_REJECTED,
        R_CONTRACT_INCOMPATIBLE,
        R_EXECUTION_FAILED,
        R_INVALID_REQUEST,
    }
    assert constants == set(REASON_CODES)
    # 每个 reason 都带统一前缀，避免和 Hub 的 reason 混在日志里认不出是谁的
    assert all(r.startswith("ai_text_") for r in REASON_CODES)


def test_redact_detail_caps_length() -> None:
    text = redact_detail(RuntimeError("x" * 500))
    assert len(text) <= 160


@pytest.mark.asyncio
async def test_task_router_generate_text_is_content_neutral() -> None:
    """TaskRouter 上的通用入口：消息原样进模型，不注入人设/洞察/内容提示。"""

    class FakeLLM:
        def __init__(self) -> None:
            self.seen: list[list[ChatMessage]] = []

        async def chat_stream(self, messages, *, temperature=0.7, max_tokens=4096):
            self.seen.append(messages)
            yield "pong"

        async def aclose(self) -> None:
            pass

    llm = FakeLLM()
    router = TaskRouter(llm=llm)
    messages = [ChatMessage(role="user", content="ping")]

    result = await router.generate_text(messages, temperature=0.1, max_tokens=32)

    assert result.text == "pong"
    assert result.provider == "" and result.model == ""
    assert [(m.role, m.content) for m in llm.seen[0]] == [("user", "ping")]


@pytest.mark.asyncio
async def test_task_router_not_configured_raises_typed_error() -> None:
    class _EmptyRegistry:
        async def resolve_role(self, role: str) -> dict | None:
            return None

        async def list_providers(self, include_secrets: bool = False) -> list[dict]:
            return []

    router = TaskRouter(registry=_EmptyRegistry())

    with pytest.raises(ProviderNotConfiguredError):
        await router.generate_text([ChatMessage(role="user", content="hi")])


@pytest.mark.asyncio
async def test_provider_401_is_credential_error_not_generic_runtime_error() -> None:
    """OpenAICompatProvider 把 401 变成类型化错误——适配器靠类型而不是错误串分类。"""
    from backend.ai.providers.openai_compat import OpenAICompatProvider

    provider = OpenAICompatProvider(api_key="sk-bad-1234567890", base_url="https://example.com/v1")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid api key"}})

    await provider._client.aclose()
    provider._client = httpx.AsyncClient(
        base_url="https://example.com/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ProviderCredentialError) as excinfo:
        async for _ in provider.chat_stream([ChatMessage(role="user", content="hi")]):
            pass
    assert "sk-bad-1234567890" not in str(excinfo.value)
    await provider.aclose()


# ---------------- 端点（路由 → 适配器 → TaskRouter） ----------------


async def test_endpoint_serves_ai_text_over_http(client, monkeypatch) -> None:
    from backend.factory.registry import ServiceRegistry
    from backend.routers import capabilities as cap_router

    class FakeLLM:
        async def chat_stream(self, messages, *, temperature=0.7, max_tokens=4096):
            yield "hello from the model"

        async def aclose(self) -> None:
            pass

    monkeypatch.setattr(
        ServiceRegistry.get(), "ai", TaskRouter(llm=FakeLLM())
    )

    resp = await client.post("/api/capabilities/ai-text", json=OK_REQUEST)

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["value"] == {"text": "hello from the model"}
    assert cap_router.router.prefix == "/capabilities"


async def test_endpoint_returns_200_for_capability_failures(client, monkeypatch) -> None:
    """能力派发语义遵守与 Hub 相同的约定：失败也回 200，原因在 body.status/reason。"""
    from backend.factory.registry import ServiceRegistry

    monkeypatch.setattr(ServiceRegistry.get(), "ai", None)

    resp = await client.post("/api/capabilities/ai-text", json=OK_REQUEST)

    assert resp.status_code == 200
    assert resp.json() == {
        "status": "unavailable",
        "reason": "ai_text_not_configured",
        "detail": "未配置 AI 模型",
    }


async def test_endpoint_contract_mismatch_is_explicit(client, monkeypatch) -> None:
    from backend.factory.registry import ServiceRegistry

    monkeypatch.setattr(ServiceRegistry.get(), "ai", None)

    resp = await client.post(
        "/api/capabilities/ai-text",
        json={**OK_REQUEST, "contract": CAPABILITY_VERSION + 1},
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "error"
    assert resp.json()["reason"] == "ai_text_contract_incompatible"


def test_capability_route_is_listed_in_openapi() -> None:
    from backend.main import app

    paths = app.openapi()["paths"]
    assert "post" in paths["/api/capabilities/ai-text"]
