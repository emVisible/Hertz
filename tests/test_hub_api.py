"""`/api/hub` 端点判据——端到端从路由打到真的 Arborist 替身。

这一组守的是 M1 的验收线本身（spec §7 M1）：

- Arborist 不可达时，Hub 返回**明确**的 `unavailable`，而内容应用照常工作；
- 打开一个独立应用的请求真的到了 Arborist；
- 未声明的动作被本地拒绝，一个请求都不发出去。

「内容应用照常工作」不是靠读代码得出的：下面那条测试在同一次会话里先让 Hub 不可达，
再打 `/api/health`——它是内容应用与数据库、AI、调度的真链路。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from hub_fakes import closed_port_url

from backend.routers import hub as hub_router


def _configure(monkeypatch, base_url: str, *, enabled: bool = True, timeout_ms: int = 2000):
    """只替换 route 模块看到的 settings 视图。

    直接改 `backend.config.settings` 会落到 `_EffectiveSettings` 代理上，
    那是有写入行为的用户配置面——测试绝不该为了打桩去碰它。
    """
    monkeypatch.setattr(
        hub_router,
        "settings",
        SimpleNamespace(
            hub_enabled=enabled,
            hub_arborist_url=base_url,
            hub_timeout_ms=timeout_ms,
            hub_self_app="hertz",
        ),
    )


async def test_list_apps_reads_arborist_and_marks_self(client, fake_arbor, monkeypatch):
    _configure(monkeypatch, fake_arbor.base_url)

    resp = await client.get("/api/hub/apps")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["value"]["totals"] == {"apps": 5, "running": 3}
    assert [a["name"] for a in body["value"]["apps"] if a["is_self"]] == ["hertz"]
    # 同源：Hub 报的就是 Arborist 报的，中间没有第二份真相。
    assert fake_arbor.requests[-1]["path"] == "/api/apps"


async def test_arborist_down_reports_unavailable_and_content_app_still_works(
    client, monkeypatch
):
    """Hub 只是增强：Arborist 没开时它说「不可用」，内容应用一点都不受影响。"""
    _configure(monkeypatch, closed_port_url())

    hub_resp = await client.get("/api/hub/apps")
    health_resp = await client.get("/api/health")

    assert hub_resp.status_code == 200  # 不是 500：Hub 失败不许冒泡成服务故障
    assert hub_resp.json()["status"] == "unavailable"
    assert hub_resp.json()["reason"] == "arborist_unreachable"
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] in {"ok", "degraded"}


async def test_disabled_hub_makes_no_outbound_request(client, fake_arbor, monkeypatch):
    _configure(monkeypatch, fake_arbor.base_url, enabled=False)

    resp = await client.get("/api/hub/apps")

    assert resp.json()["status"] == "unavailable"
    assert resp.json()["reason"] == "hub_disabled"
    assert fake_arbor.hits == 0


async def test_open_dispatches_to_arborist(client, fake_arbor, monkeypatch):
    _configure(monkeypatch, fake_arbor.base_url)

    resp = await client.post("/api/hub/apps/ametrine/open")

    assert resp.json() == {"status": "ok", "value": {"app": "ametrine", "action": "open"}}
    assert fake_arbor.requests[-1] == {
        "method": "POST",
        "path": "/api/apps/ametrine/open",
        "x_arbor": "1",
    }


async def test_unknown_member_is_reported_as_such(client, fake_arbor, monkeypatch):
    _configure(monkeypatch, fake_arbor.base_url)

    resp = await client.post("/api/hub/apps/nope/open")

    assert resp.json()["status"] == "error"
    assert resp.json()["reason"] == "app_unknown"


@pytest.mark.parametrize("action", ["start", "stop", "rm"])
async def test_undeclared_action_never_leaves_the_process(
    client, fake_arbor, monkeypatch, action
):
    """写能力要等 M4 的配对与审计（spec §5.3.6）。现在连请求都不许发。"""
    _configure(monkeypatch, fake_arbor.base_url)

    resp = await client.post(f"/api/hub/apps/ametrine/{action}")

    assert resp.json()["status"] == "error"
    assert resp.json()["reason"] == "action_not_allowed"
    assert fake_arbor.hits == 0


async def test_open_reports_unavailable_when_arborist_is_down(client, monkeypatch):
    _configure(monkeypatch, closed_port_url())

    resp = await client.post("/api/hub/apps/ametrine/open")

    assert resp.status_code == 200
    assert resp.json()["status"] == "unavailable"
    assert resp.json()["reason"] == "arborist_unreachable"
