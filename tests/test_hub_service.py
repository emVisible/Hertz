"""Hub 映射层判据：把 Arborist 的 ListResult 收成 Hub 的稳定视图。

这一层只做三件必须做的事（裁剪、降级、白名单），所以判据也只守这三件：

1. **不外泄本机路径**：Arborist 给的 `repoDir` / `icon` 是绝对路径，Hub 一律不留。
2. **一条坏数据不连坐**：单个成员字段非法只丢它自己，其余照常显示并标 `degraded`。
3. **动作先过白名单再外呼**：未声明的动作连一个请求都不发。

映射用桩客户端而不是真 HTTP：这些是纯映射分支，用真服务器只会把
「注入一条 state 非法的成员」变成一件做不到的事。
"""

from __future__ import annotations

import json

from hub_fakes import arbor_payload

from backend.hub.contract import CapabilityResult
from backend.hub.service import HubService


class StubClient:
    """只实现 HubService 用到的三个成员；记录外呼次数用于「零外呼」判据。"""

    def __init__(
        self,
        result: CapabilityResult,
        dispatch_result: CapabilityResult | None = None,
        base_url: str = "http://127.0.0.1:8790",
    ):
        self._result = result
        self._dispatch_result = dispatch_result or CapabilityResult.ok({})
        self.base_url = base_url
        self.fetch_calls = 0
        self.dispatch_calls: list[dict] = []

    async def fetch_apps(self) -> CapabilityResult:
        self.fetch_calls += 1
        return self._result

    async def dispatch(
        self, name: str, action: str, *, credential: str | None = None, client_name: str = "hertz"
    ) -> CapabilityResult:
        self.dispatch_calls.append(
            {"name": name, "action": action, "credential": credential, "client_name": client_name}
        )
        return self._dispatch_result


class StubPairing:
    def __init__(self, credential: str | None = "test-credential-1234567890abcdef"):
        self._credential = credential

    def credential_for(self, app: str) -> str | None:
        return self._credential if app == "arborist" else None


class StubAudit:
    def __init__(self) -> None:
        self.entries: list[dict] = []

    def record(self, **entry) -> None:
        self.entries.append(entry)


def _service(
    payload: dict,
    *,
    credential: str | None = "test-credential-1234567890abcdef",
    dispatch_result: CapabilityResult | None = None,
    **kwargs,
) -> HubService:
    return HubService(
        StubClient(CapabilityResult.ok(payload), dispatch_result),
        pairing=StubPairing(credential),
        audit=StubAudit(),
        **kwargs,
    )


async def test_snapshot_uses_shared_contract_fixture():
    payload = arbor_payload()
    result = await _service(payload).snapshot()

    assert result.status == "ok"
    value = result.value
    assert value["contract"] == 1
    assert value["source"] == {"name": "arborist", "base_url": "http://127.0.0.1:8790"}
    assert [a["name"] for a in value["apps"]] == [
        "ametrine",
        "hertz",
        "arborist",
        "thistelles",
        "axiforge",
    ]
    # 当前应用标出来，界面才不用靠猜「哪个是我」。
    assert [a["name"] for a in value["apps"] if a["is_self"]] == ["hertz"]
    assert value["totals"] == {"apps": 5, "running": 3}
    assert value["unregistered_count"] == 5
    assert value["manifest_errors"] == [
        {"app": "Broken", "message": "TOML 语法错误：Expected newline at line 2, column 12"}
    ]


async def test_snapshot_never_forwards_absolute_paths():
    """契约夹具里**故意**带两条绝对路径：成员的 icon、解析失败成员的 repoDir。

    判据是整份响应序列化后不含 `/Users`——比逐字段断言更难被绕过（新加字段里
    夹带的路径也会被抓到）。
    """
    result = await _service(arbor_payload()).snapshot()

    blob = json.dumps(result.value, ensure_ascii=False)
    assert "/Users" not in blob
    assert "icon" not in blob
    for app in result.value["apps"]:
        assert set(app) == {
            "name",
            "title",
            "type",
            "state",
            "url",
            "line",
            "capabilities",
            "entry",
            "is_self",
        }


async def test_one_bad_member_degrades_instead_of_emptying_the_list():
    payload = arbor_payload()
    payload["apps"][1]["state"] = "正在运行"  # 认不出的状态灯
    result = await _service(payload).snapshot()

    assert result.status == "degraded"
    assert result.reason == "arborist_partial"
    assert "1" in (result.detail or "")
    assert len(result.value["apps"]) == 4  # 其余四条照常显示
    assert "hertz" not in [a["name"] for a in result.value["apps"]]


async def test_non_http_url_is_dropped():
    """深链只接受 http(s)：放行 `javascript:` 会让前端 window.open 变成任意协议发射器。"""
    payload = arbor_payload()
    payload["apps"][0]["url"] = "javascript:alert(1)"

    result = await _service(payload).snapshot()

    assert result.value["apps"][0]["url"] is None


async def test_member_line_with_home_path_is_scrubbed():
    payload = arbor_payload()
    payload["apps"][0]["line"] = "索引 /Users/someone/Documents/秘密 完成"

    result = await _service(payload).snapshot()

    assert result.value["apps"][0]["line"] == "索引 <path> 完成"


async def test_platform_section_is_forwarded_for_enhanced_members_only():
    """`[hertz]` 段（M2）：声明了就转发，没声明就是空的——**不伪造默认能力**。

    伪造是这里最坏的一种错：界面会显示「这个成员支持深链」，而它根本没实现。
    """
    result = await _service(arbor_payload()).snapshot()

    by_name = {a["name"]: a for a in result.value["apps"]}
    assert by_name["axiforge"]["capabilities"] == ["health", "deep-link"]
    assert by_name["axiforge"]["entry"] == "/studio/projects"
    assert by_name["hertz"]["capabilities"] == ["health", "ai-text"]
    assert by_name["hertz"]["entry"] is None
    assert by_name["arborist"]["capabilities"] == ["actions"]
    assert by_name["ametrine"]["capabilities"] == []
    assert by_name["ametrine"]["entry"] is None


async def test_platform_section_shape_is_bounded():
    """转发不等于信任：非字符串、超长、过多、非法路由一律裁掉。"""
    payload = arbor_payload()
    payload["apps"][-1]["hertz"] = {
        "contract": 1,
        "entry": "javascript:alert(1)",
        "capabilities": ["health", 42, "x" * 80, *[f"c{i}" for i in range(10)]],
    }

    result = await _service(payload).snapshot()

    axiforge = result.value["apps"][-1]
    assert axiforge["entry"] is None  # 不是应用内路由（更不是 js 伪协议）
    assert len(axiforge["capabilities"]) == 8
    assert all(isinstance(c, str) for c in axiforge["capabilities"])
    assert all(len(c) <= 40 for c in axiforge["capabilities"])


async def test_snapshot_never_forwards_secret_fields_from_manifest():
    """manifest 段里夹带的敏感字段不许进 Hub 快照（spec §5.3.7 / M3 验收）。

    模型 API key 只住在 Hertz 自己的密钥存储里；公共 manifest 与 Hub 响应都不该有它。
    """
    payload = arbor_payload()
    hertz = next(a for a in payload["apps"] if a["name"] == "hertz")
    hertz["hertz"]["api_key"] = "sk-live-1234567890abcdef"
    hertz["hertz"]["apiKey"] = "sk-live-1234567890abcdef"
    hertz["api_key"] = "sk-live-1234567890abcdef"

    result = await _service(payload).snapshot()

    blob = json.dumps(result.value, ensure_ascii=False)
    assert "sk-live-1234567890abcdef" not in blob
    assert "api_key" not in blob and "apiKey" not in blob
    hertz_out = next(a for a in result.value["apps"] if a["name"] == "hertz")
    assert hertz_out["capabilities"] == ["health", "ai-text"]


async def test_missing_apps_array_is_an_error_not_an_empty_list():
    """`{}` 或 `{apps: "nope"}` 是契约问题；渲染成「0 个应用」等于把故障说成正常。"""
    result = await _service({"apps": "nope"}).snapshot()

    assert result.status == "error"
    assert result.reason == "arborist_malformed"


async def test_upstream_failure_passes_through_untouched():
    unavailable = CapabilityResult.unavailable("arborist_unreachable", "ConnectError")
    service = HubService(StubClient(unavailable), pairing=StubPairing(), audit=StubAudit())

    result = await service.snapshot()

    assert result is unavailable


async def test_declared_action_is_dispatched():
    payload = arbor_payload()
    client = StubClient(CapabilityResult.ok(payload))
    audit = StubAudit()
    service = HubService(client, pairing=StubPairing(), audit=audit)

    result = await service.dispatch("ametrine", "open")

    assert result.status == "ok"
    assert result.value == {"app": "ametrine", "action": "open"}
    assert client.dispatch_calls == [
        {
            "name": "ametrine",
            "action": "open",
            "credential": "test-credential-1234567890abcdef",
            "client_name": "hertz",
        }
    ]
    assert audit.entries[-1]["status"] == "ok"
    assert audit.entries[-1]["target"] == "ametrine"
    assert audit.entries[-1]["action"] == "open"


async def test_undeclared_action_is_refused_without_any_call():
    """M4 仍只开 `open`；`start`/`stop` 未进 allowlist，零外呼。"""
    payload = arbor_payload()
    client = StubClient(CapabilityResult.ok(payload))
    service = HubService(client, pairing=StubPairing(), audit=StubAudit())

    result = await service.dispatch("ametrine", "stop")

    assert result.status == "error"
    assert result.reason == "action_not_allowed"
    assert client.dispatch_calls == []


async def test_invalid_member_id_is_refused_without_any_call():
    """名字会被拼进 URL 路径——不校验就是自己开了个路径穿越的入口。"""
    payload = arbor_payload()
    client = StubClient(CapabilityResult.ok(payload))
    service = HubService(client, pairing=StubPairing(), audit=StubAudit())

    result = await service.dispatch("../../etc/passwd", "open")

    assert result.status == "error"
    assert result.reason == "app_invalid_id"
    assert client.dispatch_calls == []
