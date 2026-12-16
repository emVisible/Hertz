"""Health endpoints: layered checks (DB, AI providers).

v0.8.9 AXIOM 6.5：响应带进程检查点（version/started_at/pid）——
「修复了但症状仍在」的第一嫌疑是运行中的实例是旧版本，检查点让
「运行的是什么」可观测、可确认。
"""

import os
from datetime import UTC, datetime

from fastapi import APIRouter

from backend.config import APP_VERSION
from backend.factory.registry import ServiceRegistry
from backend.infrastructure.health import run_health_checks

router = APIRouter(tags=["health"])

# v0.11.6：版本引用 config.APP_VERSION（此前此处独立硬编码 0.8.9 = 双真相源）
_PROCESS_STARTED_AT = datetime.now(UTC).isoformat()


@router.get("/health")
async def health() -> dict:
    registry = ServiceRegistry.get()
    ai = registry.ai

    async def _llm_check() -> dict:
        # v2.0：LLM 由注册表驱动，健康状态 = 是否有可用的 chat 模型
        resolved = await registry.providers.resolve_role("main") if registry.providers else None
        if resolved is None:
            return {"configured": False}
        return {
            "configured": True,
            "provider": resolved["provider_key"],
            "model": resolved["model_key"],
        }

    async def _image_check() -> dict:
        if ai is None or not ai.image_available:
            return {"configured": False}
        reachable = await ai.image_reachable()
        if not reachable:
            return {"status": "error", "configured": True, "detail": "ComfyUI unreachable"}
        return {"configured": True, "reachable": True}

    report = await run_health_checks(extra={"llm": _llm_check, "image": _image_check})
    data = report.to_dict()
    # AXIOM 6.5 运行状态检查点：版本 / 进程启动时间 / pid
    data["version"] = APP_VERSION
    data["started_at"] = _PROCESS_STARTED_AT
    data["pid"] = os.getpid()
    return data


@router.get("/arbor/status")
async def arbor_status() -> dict:
    """Arborist 成员状态契约（arborist 的 `arbor-status.md`，即本端点）：应用自报健康。

    `state` / `line` 是**冻结契约**（只加不改）。只有本地检查（DB ping / 已缓存的
    工具探测 / 磁盘），不探网络、不进一步做 LLM 检查、无副作用；Arborist 每 10s 轮询
    一次也不会改变这里的开销。

    `line` 只写检查项**名字**，不带异常详情——DB 连接串之类不该出现在状态行里。
    """
    report = await run_health_checks()
    database = report.checks.get("database", {})
    problems = [
        name for name, check in report.checks.items() if check.get("status") == "error"
    ]
    # DB 挂了 = 应用不可用（error）；其它检查项异常 = 还能用但降级（degraded）。
    state = "error" if database.get("status") == "error" else ("degraded" if problems else "ok")
    line = f"v{APP_VERSION} · 内容工作台"
    if problems:
        line += f" · 异常：{', '.join(problems)}"
    return {"state": state, "line": line}
