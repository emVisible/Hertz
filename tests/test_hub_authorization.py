"""M4 写操作授权判据：配对凭据、capability/动作 allowlist、审计、撤销与浏览器防线。

验收线（spec §7 M4）逐条落在这里：

- 未配对 / 错误凭据 / 未声明 capability / 未声明动作四类请求均被拒绝；
- 撤销配对后旧凭据立即失效，且目标应用本地功能不受影响；
- 目标应用关闭时 Hub 只显示不可用，不重试风暴；
- 每个写动作都有请求来源、目标应用、动作 ID、结果与时间摘要，不记录敏感正文；
- 浏览器跨源与 CSRF 回归测试通过（自定义头 + Origin + 预检不批外源）。
"""

from __future__ import annotations

import json
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest
from hub_fakes import closed_port_url

from backend.hub.audit import AuditLog
from backend.hub.pairing import PairingStore
from backend.routers import hub as hub_router

CSRF = {"X-Hertz-Hub": "1"}


def _configure(
    monkeypatch,
    base_url: str,
    *,
    data_dir: Path,
    enabled: bool = True,
    timeout_ms: int = 2000,
    frontend_port: int = 3000,
):
    monkeypatch.setattr(
        hub_router,
        "settings",
        SimpleNamespace(
            hub_enabled=enabled,
            hub_arborist_url=base_url,
            hub_timeout_ms=timeout_ms,
            hub_self_app="hertz",
            data_dir=str(data_dir),
            frontend_port=frontend_port,
        ),
    )


def _pairing_file(tmp_path: Path) -> Path:
    return tmp_path / "platform" / "pairings.json"


def _audit_file(tmp_path: Path) -> Path:
    return tmp_path / "platform" / "audit.jsonl"


async def _pair(client) -> dict:
    resp = await client.post("/api/hub/pairings/arborist", headers=CSRF)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_pairing_persists_with_restricted_permissions_and_never_echoes_credential(
    client, fake_arbor, monkeypatch, tmp_path
):
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)

    body = await _pair(client)

    assert body == {"status": "ok", "value": {"app": "arborist", "paired": True}}
    path = _pairing_file(tmp_path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    stored = json.loads(path.read_text(encoding="utf-8"))
    credential = stored["pairings"]["arborist"]["credential"]
    assert len(credential) >= 32
    # 配对接口/列表都不回显凭据
    assert credential not in json.dumps(body)
    listed = await client.get("/api/hub/pairings")
    assert listed.status_code == 200
    assert listed.json()["status"] == "ok"
    paired_at = stored["pairings"]["arborist"]["paired_at"]
    assert listed.json()["value"]["items"] == [
        {"app": "arborist", "paired": True, "paired_at": paired_at}
    ]
    assert credential not in listed.text


async def test_unpaired_action_is_401_and_sends_nothing(client, fake_arbor, monkeypatch, tmp_path):
    """未配对：HTTP 401 pairing_missing，零外呼（连快照都不查）。"""
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)

    resp = await client.post("/api/hub/apps/ametrine/open", headers=CSRF)

    assert resp.status_code == 401
    assert resp.json()["detail"] == "pairing_missing"
    assert fake_arbor.hits == 0
    audit = (await client.get("/api/hub/audit")).json()["value"]["items"]
    assert audit[-1]["status"] == "denied"
    assert audit[-1]["reason"] == "pairing_missing"
    assert audit[-1]["target"] == "ametrine"
    assert audit[-1]["action"] == "open"


async def test_wrong_credential_is_401_pairing_invalid_and_not_retried(
    client, fake_arbor, monkeypatch, tmp_path
):
    """Hub 手里有凭据但对端不认（被撤销/被换过）→ 401 pairing_invalid，动作只打一次。"""
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    await _pair(client)
    fake_arbor.pairings["hertz"] = "some-other-credential-1234567890a"  # 对端说「不是这把」

    resp = await client.post("/api/hub/apps/ametrine/open", headers=CSRF)

    assert resp.status_code == 401
    assert resp.json()["detail"] == "pairing_invalid"
    action_calls = [r for r in fake_arbor.requests if r["path"] == "/api/apps/ametrine/open"]
    assert len(action_calls) == 1, "错误凭据不许重试"
    audit = (await client.get("/api/hub/audit")).json()["value"]["items"]
    assert audit[-1]["status"] == "denied"
    assert audit[-1]["reason"] == "pairing_invalid"


async def test_undeclared_capability_is_rejected_without_action_call(
    client, fake_arbor, monkeypatch, tmp_path
):
    """执行应用没在 manifest 声明 `actions` 能力 → 200+body error，动作零外呼。"""
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    await _pair(client)
    for app in fake_arbor._payload["apps"]:
        if app["name"] == "arborist":
            app.pop("hertz", None)
    before = len(fake_arbor.requests)

    resp = await client.post("/api/hub/apps/ametrine/open", headers=CSRF)

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "error"
    assert body["reason"] == "capability_not_declared"
    new_requests = fake_arbor.requests[before:]
    assert [r["path"] for r in new_requests] == ["/api/apps"]
    audit = (await client.get("/api/hub/audit")).json()["value"]["items"]
    assert audit[-1]["reason"] == "capability_not_declared"


async def test_undeclared_action_is_rejected_and_audited(
    client, fake_arbor, monkeypatch, tmp_path
):
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    await _pair(client)
    before = len(fake_arbor.requests)

    resp = await client.post("/api/hub/apps/ametrine/start", headers=CSRF)

    assert resp.status_code == 200
    assert resp.json()["reason"] == "action_not_allowed"
    assert len(fake_arbor.requests) == before
    audit = (await client.get("/api/hub/audit")).json()["value"]["items"]
    assert audit[-1]["reason"] == "action_not_allowed"


async def test_revocation_invalidates_old_credential_immediately(
    client, fake_arbor, monkeypatch, tmp_path
):
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    await _pair(client)
    old = fake_arbor.pairings["hertz"]
    assert (await client.post("/api/hub/apps/ametrine/open", headers=CSRF)).status_code == 200

    removed = await client.delete("/api/hub/pairings/arborist", headers=CSRF)

    assert removed.status_code == 200
    assert removed.json() == {"status": "ok", "value": {"app": "arborist", "paired": False}}
    assert "hertz" not in fake_arbor.pairings
    assert old not in _pairing_file(tmp_path).read_text(encoding="utf-8")
    listed = (await client.get("/api/hub/pairings")).json()["value"]["items"]
    assert listed == [{"app": "arborist", "paired": False, "paired_at": None}]

    before = len(fake_arbor.requests)
    after = await client.post("/api/hub/apps/ametrine/open", headers=CSRF)
    assert after.status_code == 401
    assert after.json()["detail"] == "pairing_missing"
    assert len(fake_arbor.requests) == before  # 本地就没凭据了，一个请求都不发
    # 目标应用（只读）不受撤销影响
    assert (await client.get("/api/hub/apps")).status_code == 200


async def test_revoke_keeps_local_pairing_when_target_unreachable(
    client, monkeypatch, tmp_path
):
    """对端不可达时不能假装撤销成功：保留本地记录 + 503，允许重试。"""
    store = PairingStore(_pairing_file(tmp_path))
    store.save("arborist", "pairing-credential-1234567890abcdef")
    _configure(monkeypatch, closed_port_url(), data_dir=tmp_path)

    resp = await client.delete("/api/hub/pairings/arborist", headers=CSRF)

    assert resp.status_code == 503
    assert store.credential_for("arborist") == "pairing-credential-1234567890abcdef"


async def test_target_down_reports_unavailable_and_does_not_retry(
    client, fake_arbor, monkeypatch, tmp_path
):
    """配对后目标应用关闭/报错：Hub 只报不可用（200+body），一次调用只打一次。"""
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    await _pair(client)
    fake_arbor.mode = "http500"
    before = len(fake_arbor.requests)

    resp = await client.post("/api/hub/apps/ametrine/open", headers=CSRF)

    assert resp.status_code == 200
    assert resp.json()["status"] == "error"
    assert resp.json()["reason"] == "arborist_http_error"
    assert len(fake_arbor.requests) == before + 1
    assert fake_arbor.requests[-1]["path"] == "/api/apps"


@pytest.mark.parametrize("method,path", [
    ("post", "/api/hub/apps/ametrine/open"),
    ("post", "/api/hub/pairings/arborist"),
    ("delete", "/api/hub/pairings/arborist"),
])
async def test_write_endpoints_require_csrf_header_and_trusted_origin(
    client, fake_arbor, monkeypatch, tmp_path, method, path
):
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    before = len(fake_arbor.requests)

    no_header = await getattr(client, method)(path)
    evil_origin = await getattr(client, method)(
        path, headers={**CSRF, "Origin": "https://evil.example"}
    )

    assert no_header.status_code == 403
    assert no_header.json()["detail"] == "request_forbidden"
    assert evil_origin.status_code == 403
    assert evil_origin.json()["detail"] == "request_forbidden"
    assert len(fake_arbor.requests) == before, "被 CSRF 拦下的请求不许产生外呼"


async def test_trusted_origin_is_accepted(client, fake_arbor, monkeypatch, tmp_path):
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    await _pair(client)
    headers = {**CSRF, "Origin": "http://localhost:3000"}

    resp = await client.post("/api/hub/apps/ametrine/open", headers=headers)

    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_cors_preflight_never_approves_foreign_origin(client):
    """跨源预检：外源拿不到 ACAO；本机前端来源才拿到。"""
    preflight_headers = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-hertz-hub",
    }
    evil = await client.options(
        "/api/hub/apps/ametrine/open",
        headers={**preflight_headers, "Origin": "https://evil.example"},
    )
    assert "access-control-allow-origin" not in {k.lower() for k in evil.headers}
    assert evil.status_code in (400, 403)

    allowed = await client.options(
        "/api/hub/apps/ametrine/open",
        headers={**preflight_headers, "Origin": "http://localhost:3000"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"


async def test_audit_log_is_summary_only_and_restricted(
    client, fake_arbor, monkeypatch, tmp_path
):
    _configure(monkeypatch, fake_arbor.base_url, data_dir=tmp_path)
    await _pair(client)
    await client.post("/api/hub/apps/ametrine/open", headers=CSRF)
    await client.post("/api/hub/apps/ametrine/start", headers=CSRF)

    body = (await client.get("/api/hub/audit?limit=10")).json()
    items = body["value"]["items"]
    assert [i["action"] for i in items[-2:]] == ["open", "start"]
    last = items[-1]
    assert set(last) >= {"ts", "source", "target", "action", "status"}
    assert last["source"] == "hertz"
    assert last["target"] == "ametrine"
    assert last["status"] == "error" and last["reason"] == "action_not_allowed"
    assert items[-2]["status"] == "ok"
    assert items[-2]["executor"] == "arborist"
    assert "credential" not in json.dumps(items)
    credential = json.loads(_pairing_file(tmp_path).read_text())["pairings"]["arborist"][
        "credential"
    ]
    assert credential not in json.dumps(items)
    assert stat.S_IMODE(_audit_file(tmp_path).stat().st_mode) == 0o600
    # 审计能被接口读回（摘要），且每行一条合法 JSON
    lines = _audit_file(tmp_path).read_text(encoding="utf-8").splitlines()
    assert all(isinstance(json.loads(line), dict) for line in lines)


def test_pairing_store_fails_closed_on_corrupt_file(tmp_path):
    path = _pairing_file(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    store = PairingStore(path)

    assert store.is_paired("arborist") is False
    assert store.credential_for("arborist") is None
    assert store.list_redacted() == []


def test_audit_log_ignores_corrupt_lines_and_clips_newlines(tmp_path):
    path = _audit_file(tmp_path)
    log = AuditLog(path)
    log.record(source="hertz", target="a\nb", action="open", status="ok")
    with path.open("a", encoding="utf-8") as fh:
        fh.write("not json\n")

    items = log.tail(10)

    assert len(items) == 1
    assert items[0]["target"] == "a b"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
