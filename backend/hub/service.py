"""把 Arborist 的 `ListResult` 映射成 Hub 自己的稳定视图，并派发白名单动作。

映射层存在的理由不是「多一层」，而是三条**必须**在这里做的裁剪：

1. **不转发绝对路径。** Arborist 的 `errors[].repoDir` 是本机真实目录，`icon` 是绝对
   路径。Hub 拿它们没有用（跨进程既不可用也不该暴露），而错误信息里带完整路径会把
   用户目录结构摊到界面上（spec §5.3.7）。
2. **不转发认不出的成员。** 单个成员字段非法只丢它自己并计入 `degraded`，
   不因为一条坏数据让整张列表变空（AGENTS.md 不变量 5 的同一条道理）。
3. **动作先过白名单再外呼。** 未声明的动作连一个字节都不发出去（spec §5.3.4）。
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from backend.hub.client import ArboristClient
from backend.hub.contract import (
    APP_TYPES,
    CONTRACT_VERSION,
    HUB_ACTIONS,
    LIGHT_STATES,
    R_ACTION_NOT_ALLOWED,
    R_APP_INVALID_ID,
    R_ARBORIST_MALFORMED,
    R_ARBORIST_PARTIAL,
    CapabilityResult,
)

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_HTTP_RE = re.compile(r"^https?://", re.IGNORECASE)
#: 应用内路由（`/studio/projects`）。不是主机路径——Hub 只做形状约束，不做存在性判断。
_ENTRY_RE = re.compile(r"^/[A-Za-z0-9/_-]{0,120}$")
#: 本机绝对路径的几种常见根。/var 一并收进来是因为 /var/folders 是 macOS 临时目录。
_ABS_PATH_RE = re.compile(r"(?:/Users|/home|/private|/var|/Volumes|/opt)/[^\s\"']*")
_DETAIL_LIMIT = 200


def _clip(value: object, limit: int = _DETAIL_LIMIT) -> str:
    """压平 + 去绝对路径 + 截断。顺序不能反：先截断会把路径切成半截，正则就认不出了。"""
    text = _ABS_PATH_RE.sub("<path>", str(value)).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _leaf(path: object) -> str:
    """目录只留最后一段。Hub 不需要知道它住在哪。"""
    text = str(path or "").replace("\\", "/").rstrip("/")
    return PurePosixPath(text).name or "unknown"


def _map_apps(raw_apps: list, self_app: str) -> tuple[list[dict], int]:
    apps: list[dict] = []
    dropped = 0
    for item in raw_apps:
        if not isinstance(item, dict):
            dropped += 1
            continue
        name = item.get("name")
        app_type = item.get("type")
        state = item.get("state")
        if (
            not isinstance(name, str)
            or not _NAME_RE.match(name)
            or app_type not in APP_TYPES
            or state not in LIGHT_STATES
        ):
            dropped += 1
            continue
        url = item.get("url")
        line = item.get("line")
        # `[hertz]` 段由 Arborist 用 SDK 校验过（坏清单根本进不来），这里只做形状约束：
        # 字符串、有上限、不认识的字段一律丢弃。能力词表不在 Python 侧再抄一份——
        # 抄一份就多一个会漂的真相（词汇表的作者是 arborist/sdk/src/contract.ts）。
        hertz = item.get("hertz")
        hertz = hertz if isinstance(hertz, dict) else {}
        raw_caps = hertz.get("capabilities")
        capabilities = (
            [_clip(c, 40) for c in raw_caps if isinstance(c, str)][:8]
            if isinstance(raw_caps, list)
            else []
        )
        entry = hertz.get("entry")
        entry = entry if isinstance(entry, str) and _ENTRY_RE.match(entry) else None
        apps.append(
            {
                "name": name,
                "title": _clip(item.get("title") or name, 80),
                "type": app_type,
                "state": state,
                # 深链只接受 http(s)：这一层若放行 `javascript:` / `file:`，
                # 前端 window.open 就成了任意协议发射器。
                "url": url if isinstance(url, str) and _HTTP_RE.match(url) else None,
                "line": _clip(line) if isinstance(line, str) and line else None,
                # 平台增强：没有 [hertz] 的成员这里是空数组/None，界面据此不显示徽标。
                "capabilities": capabilities,
                "entry": entry,
                "is_self": name == self_app,
                # icon 刻意不映射：跨进程的绝对路径既不可用也不该外泄。
            }
        )
    return apps, dropped


def _map_errors(raw_errors: list) -> list[dict]:
    out: list[dict] = []
    for item in raw_errors:
        if not isinstance(item, dict):
            continue
        out.append({"app": _leaf(item.get("repoDir")), "message": _clip(item.get("message", ""))})
    return out


class HubService:
    """Hub 的全部业务判断都在这里，路由只做参数校验与转手。"""

    def __init__(self, client: ArboristClient, self_app: str = "hertz") -> None:
        self._client = client
        self._self_app = self_app

    @property
    def base_url(self) -> str:
        return self._client.base_url

    async def snapshot(self) -> CapabilityResult:
        raw = await self._client.fetch_apps()
        if raw.status != "ok" or raw.value is None:
            return raw

        payload = raw.value
        apps_raw = payload.get("apps")
        if not isinstance(apps_raw, list):
            # 形状不对是**契约**问题，不是「空列表」——别把坏答复渲染成「没应用」。
            return CapabilityResult.error(R_ARBORIST_MALFORMED, "apps 不是数组")

        apps, dropped = _map_apps(apps_raw, self._self_app)
        raw_errors = payload.get("errors")
        manifest_errors = _map_errors(raw_errors if isinstance(raw_errors, list) else [])
        unregistered = payload.get("unregisteredCount")
        value = {
            "contract": CONTRACT_VERSION,
            "source": {"name": "arborist", "base_url": self.base_url},
            "apps": apps,
            "manifest_errors": manifest_errors,
            "unregistered_count": unregistered if isinstance(unregistered, int) else 0,
            "totals": {
                "apps": len(apps),
                "running": sum(1 for a in apps if a["state"] == "running"),
            },
        }
        if dropped:
            return CapabilityResult.degraded(
                value, R_ARBORIST_PARTIAL, f"{dropped} 个成员状态无法解析"
            )
        return CapabilityResult.ok(value)

    async def dispatch(self, name: str, action: str) -> CapabilityResult:
        if action not in HUB_ACTIONS:
            return CapabilityResult.error(
                R_ACTION_NOT_ALLOWED, f"未声明的动作：{_clip(action, 40)}"
            )
        if not _NAME_RE.match(name or ""):
            # 名字会被拼进 URL 路径——不校验就等于把路径穿越的入口开在自己这边。
            return CapabilityResult.error(R_APP_INVALID_ID, "成员 ID 非法")
        result = await self._client.dispatch(name, action)
        if result.status != "ok":
            return result
        return CapabilityResult.ok({"app": name, "action": action})
