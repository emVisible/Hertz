"""平台 Hub 路由：只做参数校验与转手，不含业务判断。

## 端点是「能力派发」语义，不是资源语义

所有 Hub 端点都回 **200**，结果放在 body 的 `status` 里（ok / degraded / unavailable /
error）。理由很具体：Hub 要回答的问题不是「这个资源存不存在」，而是「这项能力现在能不能
用、为什么不能用」。把它编成 404/503 会让客户端只能拿到一段人类可读的英文，拿不到
机器可读的原因码——而界面是双语的，原因必须由前端按码取文案。

唯一的例外留给 M4：配对凭据与撤销属于 **HTTP 层的拒绝**（401/403），那些不该进入派发。
见 `docs/HUB.md`「M4 预留」。
"""

from __future__ import annotations

from fastapi import APIRouter

from backend.config import settings
from backend.hub.client import ArboristClient
from backend.hub.contract import R_HUB_DISABLED, CapabilityResult
from backend.hub.service import HubService

router = APIRouter(prefix="/hub", tags=["hub"])


def build_service() -> HubService:
    """按当前配置造一个 service。每次请求现造：客户端没有连接池需要复用，
    而配置改了要立刻生效（用户手动改端口/关掉 Hub 之后不该等重启）。"""
    client = ArboristClient(
        base_url=settings.hub_arborist_url,
        timeout_s=settings.hub_timeout_ms / 1000,
    )
    return HubService(client, self_app=settings.hub_self_app)


@router.get("/apps")
async def list_hub_apps() -> dict:
    """已注册应用 + 状态 + 入口。Arborist 不可达时返回 `unavailable`，不是 5xx。"""
    if not settings.hub_enabled:
        return CapabilityResult.unavailable(R_HUB_DISABLED, "hub_enabled=False").to_dict()
    return (await build_service().snapshot()).to_dict()


@router.post("/apps/{name}/{action}")
async def hub_app_action(name: str, action: str) -> dict:
    """派发白名单动作（当前只有 `open`）。未声明动作在发请求前就被拒绝。"""
    if not settings.hub_enabled:
        return CapabilityResult.unavailable(R_HUB_DISABLED, "hub_enabled=False").to_dict()
    return (await build_service().dispatch(name, action)).to_dict()
