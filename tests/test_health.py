"""Health and config endpoint tests."""


import pytest
from httpx import AsyncClient

from backend.infrastructure.health import check_disk, check_tools


@pytest.mark.asyncio
async def test_health_ok(client: AsyncClient) -> None:
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in {"ok", "degraded"}
    assert "database" in data["checks"]
    assert data["checks"]["database"]["status"] == "ok"


@pytest.mark.asyncio
async def test_health_tools_and_disk(client: AsyncClient) -> None:
    resp = await client.get("/api/health")
    data = resp.json()
    tools = data["checks"]["tools"]
    assert tools["status"] in {"ok", "warning"}
    assert tools["tools"]["ffmpeg"]["status"] in {"ok", "warning", "error"}  # v0.8.8 libass 缺失→warning  # noqa: E501
    assert "disk" in data["checks"]
    assert data["checks"]["disk"]["status"] in {"ok", "warning"}
    assert data["checks"]["disk"]["free_gb"] > 0


@pytest.mark.asyncio
async def test_logs_history_and_checkpoint(client: AsyncClient) -> None:
    """v0.8.9：/api/logs 历史端点可用（/logs/buffer 死端点已删，AXIOM 46）；
    /health 带进程检查点（AXIOM 6.5）。"""
    resp = await client.get("/api/logs?limit=20")
    assert resp.status_code == 200
    data = resp.json()
    assert "lines" in data
    assert isinstance(data["lines"], list)
    assert data["count"] == len(data["lines"])

    health = (await client.get("/api/health")).json()
    assert "version" in health and "started_at" in health and "pid" in health


@pytest.mark.asyncio
async def test_ai_status(client: AsyncClient) -> None:
    resp = await client.get("/api/ai/status")
    assert resp.status_code == 200
    data = resp.json()
    assert set(data["status"]) == {"llm", "image", "tts"}


@pytest.mark.asyncio
async def test_config_never_leaks_secrets(client: AsyncClient) -> None:
    resp = await client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "deepseek_api_key" not in data
    assert "secret_key" not in data
    assert "database_url" not in data


@pytest.mark.asyncio
async def test_config_rejects_disallowed_runtime_override(client: AsyncClient) -> None:
    resp = await client.patch("/api/config", json={"overrides": {"secret_key": "hacked"}})
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_check_tools_reports_each_tool() -> None:
    result = await check_tools()
    # v0.8.8：工具集扩展（biliup/edge-tts），ffmpeg 允许 warning（libass 缺失）
    assert set(result["tools"]) == {"ffmpeg", "ffprobe", "biliup", "yt-dlp", "edge-tts"}
    for tool in result["tools"].values():
        assert tool["status"] in {"ok", "warning", "error"}


@pytest.mark.asyncio
async def test_check_disk_reports_free_space() -> None:
    result = await check_disk(min_free_gb=0.001)
    assert result["status"] == "ok"
    assert result["free_gb"] > 0
    assert result["total_gb"] > 0


@pytest.mark.asyncio
async def test_validation_error_shapes_422(client: AsyncClient) -> None:
    resp = await client.post("/api/pipeline/items/not-a-uuid/approve")
    assert resp.status_code == 422
    body = resp.json()
    assert body["detail"] == "validation error"
    assert isinstance(body["errors"], list)


@pytest.mark.asyncio
async def test_arbor_status_contract(client: AsyncClient) -> None:
    """Arborist 冻结契约（arborist 的 arbor-status 文档）：state + line，< 1KB。"""
    resp = await client.get("/api/arbor/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["state"] in {"ok", "degraded", "error"}
    assert isinstance(data["line"], str) and data["line"]
    assert len(resp.content) < 1024


@pytest.mark.asyncio
async def test_arbor_status_maps_db_failure_to_error(client, monkeypatch) -> None:
    """DB 挂了 → state=error（应用不可用）；单个非 DB 检查项坏 → degraded。"""
    from backend.infrastructure.health import HealthReport
    from backend.routers import health as health_router

    async def fake_checks(*_a, **_k):
        return HealthReport(
            status="degraded",
            checks={
                "database": {"status": "error", "detail": "postgresql://secret@host/db"},
                "tools": {"status": "ok"},
                "disk": {"status": "ok"},
            },
        )

    monkeypatch.setattr(health_router, "run_health_checks", fake_checks)
    data = (await client.get("/api/arbor/status")).json()
    assert data["state"] == "error"
    assert "database" in data["line"]
    # 状态行不得泄露异常详情（连接串等）
    assert "secret" not in data["line"]
