"""Hertz 能力索引清单的契约判据（P0，2026-12-19 定位重估）。

Hertz 根目录的 `capabilities.toml` 按 Arborist 的能力索引契约（`docs/capabilities.md`）
声明**保留的核心能力**，供 Arborist 的 `/api/capabilities` 与 MCP agent 发现；
它同时是定位的机器可读边界：不声明采集/视频工厂/策略等已退役方向。

守三件事：
1. 文件本身符合 Arborist v1 契约（字段、长度、唯一性、docs 存在、日期）；
2. `entry.api` 里写的每个 HTTP 端点都真的在 FastAPI 路由表里（不许写幽灵入口）；
3. 声明集合落在新定位内（四核 + 无退役关键词）。
"""

from __future__ import annotations

import re
import tomllib
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "capabilities.toml"

TOP_KEYS = {"version", "capability"}
CAP_KEYS = {
    "id",
    "title",
    "aliases",
    "summary",
    "preconditions",
    "entry",
    "side_effects",
    "smoke",
    "docs",
    "owner",
    "updated",
}
ENTRY_KEYS = {"ui", "cli", "api", "mcp"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,63}$")
API_TOKEN_RE = re.compile(r"(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(/api/[A-Za-z0-9_./{}-]+)")

CORE_IDS = {"asset.library", "studio.content", "typeset.mdstudio", "ai.base"}
RETIRED_KEYWORDS = ("collect", "publish", "strategy", "channel", "insight", "monoline")


def _load() -> dict:
    assert MANIFEST.is_file(), "Hertz 缺 capabilities.toml（能力索引清单）"
    return tomllib.loads(MANIFEST.read_text(encoding="utf-8"))


def test_capabilities_manifest_follows_arborist_contract() -> None:
    raw_bytes = MANIFEST.read_bytes()
    assert len(raw_bytes) <= 64 * 1024, "capabilities.toml 超过 64 KiB 上限"
    raw = _load()
    assert set(raw) <= TOP_KEYS, f"顶层未知字段：{set(raw) - TOP_KEYS}"
    assert raw.get("version") == 1, "version 只能是 1"
    caps = raw.get("capability")
    assert isinstance(caps, list) and 1 <= len(caps) <= 50

    today = date.today()
    seen: set[str] = set()
    for cap in caps:
        cid = cap.get("id")
        assert isinstance(cid, str) and ID_RE.match(cid), f"非法 id：{cid!r}"
        assert cid not in seen, f"id 重复：{cid}"
        seen.add(cid)
        assert set(cap) <= CAP_KEYS, f"{cid}: 未知字段 {set(cap) - CAP_KEYS}"

        title = cap.get("title")
        assert isinstance(title, str) and 1 <= len(title.strip()) <= 80, f"{cid}: title 长度"
        owner = cap.get("owner")
        assert isinstance(owner, str) and 1 <= len(owner.strip()) <= 80, f"{cid}: owner"
        updated = cap.get("updated")
        assert isinstance(updated, str), f"{cid}: updated 必填"
        assert date.fromisoformat(updated) <= today, f"{cid}: updated 不得晚于今天"

        aliases = cap.get("aliases", [])
        assert isinstance(aliases, list) and len(aliases) <= 8
        for a in aliases:
            assert isinstance(a, str) and 1 <= len(a.strip()) <= 40, f"{cid}: alias 非法 {a!r}"
        for key, limit in (
            ("summary", 200),
            ("preconditions", 200),
            ("side_effects", 200),
            ("smoke", 300),
        ):
            if key in cap:
                v = cap[key]
                assert isinstance(v, str) and 0 < len(v.strip()) <= limit, f"{cid}: {key} 非法"

        entry = cap.get("entry")
        assert isinstance(entry, dict), f"{cid}: entry 必填"
        assert set(entry) <= ENTRY_KEYS, f"{cid}: entry 未知类型 {set(entry) - ENTRY_KEYS}"
        non_empty = [v for v in entry.values() if isinstance(v, str) and v.strip()]
        assert non_empty and len(non_empty) == len(entry), f"{cid}: entry 至少一项且都非空"
        for v in entry.values():
            assert isinstance(v, str) and 1 <= len(v.strip()) <= 300

        docs = cap.get("docs")
        if docs is not None:
            assert isinstance(docs, str) and docs.strip(), f"{cid}: docs 不能为空"
            assert not Path(docs).is_absolute() and ".." not in Path(docs).parts, (
                f"{cid}: docs 必须是仓内相对路径"
            )
            target = ROOT / docs
            assert target.is_file(), f"{cid}: docs 指向的文件不存在：{docs}"
        assert docs or cap.get("smoke"), f"{cid}: smoke 与 docs 至少一项"


def test_declared_api_entries_exist_in_real_router() -> None:
    """entry.api 的每个「方法 + /api/...」都必须是 FastAPI 真实注册的路由。"""
    from backend.main import app

    paths = app.openapi()["paths"]
    tokens: list[tuple[str, str, str]] = []
    for cap in _load()["capability"]:
        api = cap.get("entry", {}).get("api")
        if api:
            for method, path in API_TOKEN_RE.findall(api):
                tokens.append((cap["id"], method, path))
    assert tokens, "清单里没有任何可核对的 API 入口——至少核心能力要给出真实端点"

    missing = []
    for cid, method, path in tokens:
        methods = paths.get(path)
        if methods is None or method.lower() not in methods:
            missing.append(f"{cid}: {method} {path}")
    assert not missing, "这些声明的 API 入口不存在于真实路由表: " + "; ".join(missing)


def test_declared_capabilities_stay_within_positioning() -> None:
    """声明边界 = 新定位：四核能力，且不得声明已退役方向。"""
    ids = {cap["id"] for cap in _load()["capability"]}
    assert CORE_IDS <= ids, f"缺少核心能力声明：{CORE_IDS - ids}"
    bogus = [i for i in ids if any(k in i.lower() for k in RETIRED_KEYWORDS)]
    assert not bogus, f"清单声明了已退役方向的候选：{bogus}"
