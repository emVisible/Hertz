"""平台 Hub 路由：只做参数校验、CSRF/来源防线与转手，不含业务判断。

## 端点是「能力派发」语义，不是资源语义

读端点（`/api/hub/apps`、`/api/hub/pairings`、`/api/hub/audit`）回 **200**，
结果放在 body 的 `status` 里（ok / degraded / unavailable / error）。理由很具体：
Hub 要回答的问题不是「这个资源存不存在」，而是「这项能力现在能不能用、为什么不能用」。

**M4 的鉴权失败是例外（D-236 / D-240）**：配对凭据缺失/错误走 HTTP 401/403
（`HTTPException(detail=reason码)`），不进入 200+body 语义；allowlist 类拒绝
（未声明动作/未声明 capability）仍走 200+body（它们是契约范围问题，不是身份问题）。

## 写端点的 CSRF 防线（M4）

所有改变状态或触发动作的 Hub 端点都要求：

- 自定义头 `X-Hertz-Hub: 1` —— 跨源页面无法在不经 CORS 预检的情况下添加，而本服务
  的 CORS 白名单只有本机前端（`backend/main.py`，永不 `*`）；
- 若带 `Origin`，必须是本机前端来源（`null` 放行：Electron 打包态 file:// 会带它）。

这不是身份认证——身份由配对凭据承担（`backend/hub/pairing.py`）。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request

from backend.config import settings
from backend.hub.audit import AuditLog
from backend.hub.client import ArboristClient
from backend.hub.contract import (
    PAIRABLE_APPS,
    R_HUB_DISABLED,
    R_PAIRING_INVALID,
    R_PAIRING_MISSING,
    R_REQUEST_FORBIDDEN,
    CapabilityResult,
    HubAuthError,
)
from backend.hub.pairing import PairingStore, generate_credential
from backend.hub.service import HubService

router = APIRouter(prefix="/hub", tags=["hub"])

#: CSRF 防线要求的自定义头（不是身份；身份是配对凭据）。
CSRF_HEADER = "x-hertz-hub"

#: 配对可针对的执行应用（由 allowlist 推导）。
_PAIRABLE = PAIRABLE_APPS


def _platform_dir() -> Path:
    return Path(settings.data_dir) / "platform"


def build_pairing_store() -> PairingStore:
    return PairingStore(_platform_dir() / "pairings.json")


def build_audit_log() -> AuditLog:
    return AuditLog(_platform_dir() / "audit.jsonl")


def _allowed_origins() -> set[str]:
    port = getattr(settings, "frontend_port", 3000)
    return {f"http://localhost:{port}"}


def require_write(request: Request) -> None:
    """写端点的 CSRF/来源防线。不通过一律 HTTP 403 ``request_forbidden``。"""
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status_code=403, detail=R_REQUEST_FORBIDDEN)
    origin = request.headers.get("origin")
    if origin and origin != "null" and origin not in _allowed_origins():
        raise HTTPException(status_code=403, detail=R_REQUEST_FORBIDDEN)


def build_client() -> ArboristClient:
    """按当前配置造一个客户端。每次请求现造：没有连接池需要复用，配置改了立即生效。"""
    return ArboristClient(
        base_url=settings.hub_arborist_url,
        timeout_s=settings.hub_timeout_ms / 1000,
    )


def build_service() -> HubService:
    """Hub 服务（读快照 + 派发动作）。每次请求现造，配对/审计存储也读当前配置。"""
    return HubService(
        build_client(),
        self_app=settings.hub_self_app,
        pairing=build_pairing_store(),
        audit=build_audit_log(),
    )


@router.get("/apps")
async def list_hub_apps() -> dict:
    """已注册应用 + 状态 + 入口。Arborist 不可达时返回 `unavailable`，不是 5xx。"""
    if not settings.hub_enabled:
        return CapabilityResult.unavailable(R_HUB_DISABLED, "hub_enabled=False").to_dict()
    return (await build_service().snapshot()).to_dict()


@router.post("/apps/{name}/{action}")
async def hub_app_action(name: str, action: str, request: Request) -> dict:
    """派发白名单动作（当前只有 `open`）。

    - 未带 CSRF 头/外源 Origin → HTTP 403 `request_forbidden`
    - 未配对 → HTTP 401 `pairing_missing`
    - 对端凭据被拒 → HTTP 401 `pairing_invalid`
    - 未声明动作 / 未声明 capability → 200 + body error（契约范围问题）
    """
    require_write(request)
    if not settings.hub_enabled:
        return CapabilityResult.unavailable(R_HUB_DISABLED, "hub_enabled=False").to_dict()
    try:
        return (await build_service().dispatch(name, action)).to_dict()
    except HubAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.reason) from exc


@router.get("/pairings")
async def list_pairings() -> dict:
    """配对状态摘要。**不返回凭据本身**。"""
    if not settings.hub_enabled:
        return CapabilityResult.unavailable(R_HUB_DISABLED, "hub_enabled=False").to_dict()
    store = build_pairing_store()
    items = [
        {
            "app": app,
            "paired": store.is_paired(app),
            "paired_at": store.paired_at(app),
        }
        for app in sorted(_PAIRABLE)
    ]
    return CapabilityResult.ok({"items": items}).to_dict()


@router.post("/pairings/{app}")
async def pair_app(app: str, request: Request) -> dict:
    """与执行应用首次配对：生成随机凭据 → 登记到对端 → 本地落盘（0600）。

    不返回凭据（只回配对状态）；凭据只活在 Hub 用户配置目录与对端的哈希里。
    """
    require_write(request)
    if not settings.hub_enabled:
        raise HTTPException(status_code=503, detail=R_HUB_DISABLED)
    if app not in _PAIRABLE:
        raise HTTPException(status_code=404, detail="pairing_unsupported_app")
    store = build_pairing_store()
    credential = store.credential_for(app) or generate_credential()
    result = await build_client().pair(credential)
    if result.status != "ok":
        # 对端不可达 → 503；对端拒绝（如 409 已有不同凭据）→ 502。
        status_code = 503 if result.status == "unavailable" else 502
        raise HTTPException(status_code=status_code, detail=result.reason or "pair_failed")
    store.save(app, credential)
    return CapabilityResult.ok({"app": app, "paired": True}).to_dict()


@router.delete("/pairings/{app}")
async def unpair_app(app: str, request: Request) -> dict:
    """撤销配对：先让对端删掉哈希，再删本地凭据。

    对端已经拒绝这把凭据（401）也算撤销完成（对端已不认它），仍删本地记录；
    对端不可达则保留本地记录并回 503，允许重试——不能在目标还认旧凭据时假装撤销成功。
    """
    require_write(request)
    if not settings.hub_enabled:
        raise HTTPException(status_code=503, detail=R_HUB_DISABLED)
    if app not in _PAIRABLE:
        raise HTTPException(status_code=404, detail="pairing_unsupported_app")
    store = build_pairing_store()
    credential = store.credential_for(app)
    if not credential:
        raise HTTPException(status_code=404, detail=R_PAIRING_MISSING)
    result = await build_client().unpair(credential)
    if result.status == "ok" or result.reason == R_PAIRING_INVALID:
        store.remove(app)
        return CapabilityResult.ok({"app": app, "paired": False}).to_dict()
    status_code = 503 if result.status == "unavailable" else 502
    raise HTTPException(status_code=status_code, detail=result.reason or "unpair_failed")


@router.get("/audit")
async def hub_audit(limit: int = Query(50, ge=1, le=200)) -> dict:
    """最近写动作审计摘要（时间顺序：旧 → 新）。"""
    if not settings.hub_enabled:
        return CapabilityResult.unavailable(R_HUB_DISABLED, "hub_enabled=False").to_dict()
    return CapabilityResult.ok({"items": build_audit_log().tail(limit)}).to_dict()
