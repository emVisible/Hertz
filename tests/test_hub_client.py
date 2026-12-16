"""Hub ↔ Arborist 传输层判据（真 HTTP，不是 mock 传输层）。

每条断言都对着一个**真实会发生的形状**，而不是「代码里那个分支」：

- 缺 `X-Arbor` 头 → 403 + 纯文本（真实 Arborist 的 CSRF 防线就是这么回的）
- 动作端点 → 202 空体
- 对端没开 → 连接被拒（不是超时，也不该是 500）
- 对端卡住 → 超时（要与「没开」分开）
- 对端回 500 / HTML → 我们自己不许崩，也不许把它当成「空列表」

最后一条是这组判据的重点：`unavailable` 绝不能被当成空结果或成功（spec §4.3）。
"""

from __future__ import annotations

import time

import pytest
from hub_fakes import closed_port_url

from backend.hub.client import ArboristClient


async def test_fetch_apps_ok_and_sends_csrf_header(fake_arbor):
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    result = await client.fetch_apps()

    assert result.status == "ok"
    assert [a["name"] for a in result.value["apps"]][:3] == ["ametrine", "hertz", "arborist"]
    # 判据落在**服务端看到的事实**上：头真的发出去了（少了它线上就是 403）。
    assert fake_arbor.requests[-1]["x_arbor"] == "1"


async def test_forbidden_is_not_mistaken_for_unreachable(fake_arbor, monkeypatch):
    """403 = 对端活着、拒绝了我们；必须报 `error`，不能报成「不可达」。

    混成一种结果，排查方向就反了：人会去查 Arborist 有没有开，而真正的问题是
    Hub 少发了一个请求头。
    """
    monkeypatch.setattr("backend.hub.client.ARBOR_HEADERS", {})
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    result = await client.fetch_apps()

    assert result.status == "error"
    assert result.reason == "arborist_forbidden"
    assert fake_arbor.hits == 1


async def test_unreachable_is_unavailable_and_fails_fast():
    client = ArboristClient(closed_port_url(), timeout_s=2.0)

    started = time.monotonic()
    result = await client.fetch_apps()
    elapsed = time.monotonic() - started

    assert result.status == "unavailable"
    assert result.reason == "arborist_unreachable"
    # 「连接被拒」应该是立刻失败；如果这里花掉接近 timeout，说明我们在等一个
    # 不该等的超时——那会让 Hub 页面白屏 1.2 秒。
    assert elapsed < 1.0, elapsed


async def test_timeout_is_distinguishable_from_unreachable(fake_arbor):
    fake_arbor.delay = 0.6
    client = ArboristClient(fake_arbor.base_url, timeout_s=0.1)

    result = await client.fetch_apps()

    assert result.status == "unavailable"
    assert result.reason == "arborist_timeout"


async def test_non_json_body_is_malformed_not_empty(fake_arbor):
    """HTML 门户页回 200 时，`response.json()` 会抛；不许把异常吞成「0 个应用」。"""
    fake_arbor.mode = "malformed"
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    result = await client.fetch_apps()

    assert result.status == "error"
    assert result.reason == "arborist_malformed"


async def test_http_500_is_error_and_attempted_exactly_once(fake_arbor):
    """不重试：Hub 的职责是显示不可用，不是替对端重试。

    这条同时是「重试风暴」的唯一判据——`hits == 1` 说明一次调用只发一次请求。
    """
    fake_arbor.mode = "http500"
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    result = await client.fetch_apps()

    assert result.status == "error"
    assert result.reason == "arborist_http_error"
    assert fake_arbor.hits == 1


@pytest.mark.parametrize("base_url", ["http://192.0.2.9:8790", "http://arbor.example.com:8790"])
async def test_non_loopback_target_is_refused_before_any_request(base_url):
    """控制面只能挂在回环上：误配就拒绝，且**不发出任何请求**。"""
    client = ArboristClient(base_url, timeout_s=2.0)

    started = time.monotonic()
    result = await client.fetch_apps()
    elapsed = time.monotonic() - started

    assert result.status == "error"
    assert result.reason == "arborist_not_loopback"
    assert elapsed < 0.5, elapsed


CRED = "pairing-credential-1234567890abcdef"


async def test_dispatch_open_accepts_202_with_empty_body(fake_arbor):
    fake_arbor.pairings["hertz"] = CRED
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    result = await client.dispatch("ametrine", "open", credential=CRED)

    assert result.status == "ok"
    assert result.value == {}
    assert fake_arbor.requests[-1]["path"] == "/api/apps/ametrine/open"
    assert fake_arbor.requests[-1]["x_pair_client"] == "hertz"
    assert fake_arbor.requests[-1]["x_pair_credential_sent"] is True


async def test_dispatch_unknown_app_maps_404(fake_arbor):
    fake_arbor.pairings["hertz"] = CRED
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    result = await client.dispatch("nope", "open", credential=CRED)

    assert result.status == "error"
    assert result.reason == "app_unknown"


async def test_dispatch_with_missing_or_wrong_credential_is_401(fake_arbor):
    """M4：没有配对凭据/凭据不对 → 401，映射为 pairing_invalid。"""
    fake_arbor.pairings["hertz"] = CRED
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    missing = await client.dispatch("ametrine", "open")
    wrong = await client.dispatch("ametrine", "open", credential="wrong-credential-1234567890abc")

    assert missing.status == "error" and missing.reason == "pairing_invalid"
    assert wrong.status == "error" and wrong.reason == "pairing_invalid"


async def test_pair_then_unpair_roundtrip_removes_target_credential(fake_arbor):
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    paired = await client.pair(CRED)
    assert paired.status == "ok"
    assert fake_arbor.pairings["hertz"] == CRED
    assert (await client.dispatch("ametrine", "open", credential=CRED)).status == "ok"

    removed = await client.unpair(CRED)
    assert removed.status == "ok"
    assert "hertz" not in fake_arbor.pairings
    # 旧凭据立刻失效
    after = await client.dispatch("ametrine", "open", credential=CRED)
    assert after.status == "error" and after.reason == "pairing_invalid"


async def test_unpair_with_wrong_credential_is_rejected(fake_arbor):
    fake_arbor.pairings["hertz"] = CRED
    client = ArboristClient(fake_arbor.base_url, timeout_s=2.0)

    result = await client.unpair("wrong-credential-1234567890abc")

    assert result.status == "error"
    assert result.reason == "pairing_invalid"
    assert fake_arbor.pairings["hertz"] == CRED
