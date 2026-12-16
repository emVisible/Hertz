"""Hub 写动作审计（M4，D-240）。

每个写动作（无论成功 / 上游失败 / 被拒绝）追加一行 JSON 到
``<data_dir>/platform/audit.jsonl``（权限 0600）。记录**摘要**，不记录敏感正文：

    {"ts":"2026-12-16T03:20:00Z","source":"hertz","target":"ametrine",
     "action":"open","executor":"arborist","status":"ok"}

- 请求来源：``source``（谁发起的写动作；当前固定 ``hertz`` = Hub 宿主应用）
- 目标应用：``target``
- 动作 ID：``action``
- 结果：``status``（ok / error / unavailable / denied）
- 时间摘要：``ts``（UTC ISO8601，秒精度）

**不记录**：请求体、凭据、prompt、数据库 URL、本机绝对路径。字段全部截断到上限，
即使调用方递来超长/奇怪的值也不会把一行日志撑爆或混进换行。
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger(__name__)

_FIELD_LIMIT = 80


def _clip(value: object, limit: int = _FIELD_LIMIT) -> str:
    text = " ".join(str(value).replace("\n", " ").replace("\r", " ").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class AuditLog:
    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def record(
        self,
        *,
        source: str,
        target: str,
        action: str,
        status: str,
        reason: str | None = None,
        executor: str | None = None,
    ) -> None:
        entry: dict = {
            "ts": _now(),
            "source": _clip(source, 40),
            "target": _clip(target, 64),
            "action": _clip(action, 40),
            "status": _clip(status, 20),
        }
        if executor:
            entry["executor"] = _clip(executor, 40)
        if reason:
            entry["reason"] = _clip(reason, 64)
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(fd, line.encode("utf-8"))
            finally:
                os.close(fd)
            os.chmod(self._path, 0o600)
        except OSError:
            # 审计写不进去不该让动作本身失败（但必须留下痕迹）
            logger.warning("audit log write failed", exc_info=True)

    def tail(self, limit: int = 50) -> list[dict]:
        """最近 ``limit`` 条（时间顺序，旧 → 新）。文件不存在返回空列表。"""
        limit = max(1, min(int(limit), 200))
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out: list[dict] = []
        for line in lines[-limit:]:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                out.append(item)
        return out
