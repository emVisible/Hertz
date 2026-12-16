"""Hub 侧的配对凭据存储（M4，D-240）。

配对 = Hub 与某个执行动作的应用共享一把**随机凭据**。规矩（spec §5.3.2-3）：

- 随机生成（不是固定请求头当身份），每个执行应用一把；
- 存在 Hub 自己的用户配置目录（``<data_dir>/platform/pairings.json``），
  文件权限 0600、目录 0700，**不进 repo、日志或 manifest**；
- 凭据**只**在 Hub 这一侧存明文（它要拿去出示给对端验证）；对端只存哈希。
- 读到的文件损坏/形状不对 → 当未配对（fail closed），不猜。

本模块只碰文件系统与标准库：它属于平台包，同样受 import 阻断判据约束
（`tests/test_platform_boundaries.py` 会把 `backend.hub.pairing` 一起导入）。
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from datetime import UTC, datetime
from pathlib import Path

#: 凭据的熵：32 字节 urlsafe ≈ 43 字符。够长且不含空格/分隔符。
_CREDENTIAL_BYTES = 32


def generate_credential() -> str:
    """生成一把新的配对凭据（每次配对都是新的随机值）。"""
    return secrets.token_urlsafe(_CREDENTIAL_BYTES)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class PairingStore:
    """``<data_dir>/platform/pairings.json`` 的薄封装。"""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    # ---- 内部读写 ---------------------------------------------------------------

    def _load(self) -> dict:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        pairings = raw.get("pairings")
        return pairings if isinstance(pairings, dict) else {}

    def _save(self, pairings: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self._path.parent, 0o700)
        except OSError:
            pass
        fd, tmp = tempfile.mkstemp(prefix=".pairings-", dir=str(self._path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {"version": 1, "pairings": pairings}, handle, ensure_ascii=False, indent=2
                )
                handle.write("\n")
            os.chmod(tmp, 0o600)
            os.replace(tmp, self._path)
            os.chmod(self._path, 0o600)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # ---- 公开面 ---------------------------------------------------------------

    def credential_for(self, app: str) -> str | None:
        """取某执行应用的凭据；未配对/记录损坏返回 None。"""
        record = self._load().get(app)
        if not isinstance(record, dict):
            return None
        credential = record.get("credential")
        return credential if isinstance(credential, str) and credential else None

    def is_paired(self, app: str) -> bool:
        return self.credential_for(app) is not None

    def paired_at(self, app: str) -> str | None:
        record = self._load().get(app)
        if not isinstance(record, dict):
            return None
        value = record.get("paired_at")
        return value if isinstance(value, str) and value else None

    def save(self, app: str, credential: str) -> None:
        pairings = self._load()
        pairings[app] = {"credential": credential, "paired_at": _now()}
        self._save(pairings)

    def remove(self, app: str) -> bool:
        pairings = self._load()
        if app not in pairings:
            return False
        del pairings[app]
        self._save(pairings)
        return True

    def list_redacted(self) -> list[dict]:
        """给界面/接口看的摘要：**不带**凭据本身。"""
        pairings = self._load()
        out: list[dict] = []
        for app in sorted(pairings):
            record = pairings.get(app)
            if not isinstance(record, dict):
                continue
            out.append({"app": app, "paired": True, "paired_at": record.get("paired_at")})
        return out
