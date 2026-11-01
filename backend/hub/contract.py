"""平台契约（Hub 侧实现）。

这个包是**平台**与**内容业务**之间的分界线（总体规格 §6.1）。边界不靠注释声明：
`tests/test_platform_boundaries.py` 会在装好 import 阻断器的解释器里真的 import 本包，
任何一条 `from backend.pipeline ...` 都会当场 ImportError。所以这里**不许**出现任何
业务领域 import——包括「只是借一个常量」。

坐标也在这里写清楚，避免以后有人把 Hub 当成应用运行时：

- Hub 是**控制面**：读 Arborist 的注册表与状态，派发显式动作。它不拥有应用进程，
  也不碰任何应用的数据（spec §3.1、§5.1）。
- Arborist 是**系统 companion**：进程、日志、运行态的唯一真相源。Hub 只消费其
  `/api/apps`，不复制状态、不新建第二套 supervisor（spec §2.2、§7 M1）。
- 本包不含 React/Electron/FastAPI 之外的框架依赖，也不含数据库访问。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

#: manifest 契约版本（spec §4.5：整数，从 1 开始；只增不改）。
CONTRACT_VERSION = 1

#: Arborist 三类成员（spec §4.4）。Hub 不认识第四类，也不猜。
APP_TYPES = frozenset({"web", "app", "menubar"})

#: Arborist 状态灯取值（`arborist/src/shared/types.ts:LightState`，只加不改）。
LIGHT_STATES = frozenset(
    {"stopped", "starting", "running", "stopping", "error", "blocked", "degraded"}
)

#: Hub 现阶段允许派发的动作。**未列入即拒绝**，且在发请求之前就拒绝（spec §5.3.4）。
#: 写能力的完整授权（配对凭据、审计、撤销）属于 M4，这里不提前开口子。
HUB_ACTIONS = frozenset({"open"})

# ---- reason 码：稳定、机器可读，前端按码取文案 ----------------------------------
# 不要在这里写「人话」当唯一信息：界面是双语的，服务端夹带英文/中文都会有一半场景不对。
R_HUB_DISABLED = "hub_disabled"
R_ARBORIST_UNREACHABLE = "arborist_unreachable"
R_ARBORIST_TIMEOUT = "arborist_timeout"
R_ARBORIST_FORBIDDEN = "arborist_forbidden"
R_ARBORIST_HTTP_ERROR = "arborist_http_error"
R_ARBORIST_MALFORMED = "arborist_malformed"
R_ARBORIST_NOT_LOOPBACK = "arborist_not_loopback"
R_ARBORIST_PARTIAL = "arborist_partial"
R_APP_UNKNOWN = "app_unknown"
R_APP_INVALID_ID = "app_invalid_id"
R_ACTION_NOT_ALLOWED = "action_not_allowed"

#: 全部 reason 码（判据用它做「码必须能被界面翻译」的对照，别让新码悄悄漏掉文案）。
REASON_CODES = frozenset(
    {
        R_HUB_DISABLED,
        R_ARBORIST_UNREACHABLE,
        R_ARBORIST_TIMEOUT,
        R_ARBORIST_FORBIDDEN,
        R_ARBORIST_HTTP_ERROR,
        R_ARBORIST_MALFORMED,
        R_ARBORIST_NOT_LOOPBACK,
        R_ARBORIST_PARTIAL,
        R_APP_UNKNOWN,
        R_APP_INVALID_ID,
        R_ACTION_NOT_ALLOWED,
    }
)

Status = Literal["ok", "degraded", "unavailable", "error"]


@dataclass(frozen=True)
class CapabilityResult:
    """能力调用结果（spec §4.3 的 Python 侧同形）。

    四态**必须**可区分——这是本节唯一真正重要的约束：

    - ``ok``：拿到值。
    - ``degraded``：拿到值，但有一部分没解析成功（`reason` 说哪一类）。
    - ``unavailable``：能力不存在/对端没在跑。**不得**被当成空结果或成功。
    - ``error``：对端在跑但拒绝或给不出可信答复。

    「Hub 没装」「Arborist 没跑」「契约不兼容」「执行失败」四件事糊成一个 bool，
    是这类桥接最常见的坏形状（spec §4.3 最后一段）。
    """

    status: Status
    value: dict | None = None
    reason: str | None = None
    detail: str | None = None

    @classmethod
    def ok(cls, value: dict) -> CapabilityResult:
        return cls(status="ok", value=value)

    @classmethod
    def degraded(cls, value: dict, reason: str, detail: str | None = None) -> CapabilityResult:
        return cls(status="degraded", value=value, reason=reason, detail=detail)

    @classmethod
    def unavailable(cls, reason: str, detail: str | None = None) -> CapabilityResult:
        return cls(status="unavailable", reason=reason, detail=detail)

    @classmethod
    def error(cls, reason: str, detail: str | None = None) -> CapabilityResult:
        return cls(status="error", reason=reason, detail=detail)

    def to_dict(self) -> dict:
        """线格式：只带有的字段，前端按 `status` 收窄（与 TS 的判别联合一一对应）。"""
        out: dict = {"status": self.status}
        if self.value is not None:
            out["value"] = self.value
        if self.reason is not None:
            out["reason"] = self.reason
        if self.detail is not None:
            out["detail"] = self.detail
        return out
