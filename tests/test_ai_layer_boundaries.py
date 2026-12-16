"""M3 前置判据：Hertz 通用 AI 适配器不 import Pipeline 或 Monoline（D-238）。

规格 M3 的验收第一条：「Hertz 通用 AI 适配器不再 import Pipeline 或 Monoline」。
这里用两道判据守它：

1. **静态（AST）**：`backend/ai/**` 的每一条 import——**包括函数体内的 lazy import**——
   都不许指向 `backend.pipeline` / `backend.monoline`。必须扫函数内的原因很具体：
   改造前那三处（`_insight_suffix` 的 insights、`title_and_tags` 的 display_text、
   KokoroProvider）全都藏在函数体里，只看模块顶层 import 会全部漏掉，判据等于没写。
2. **行为（import 阻断）**：在装好 import 阻断器的子解释器里真的 import `backend.ai`
   的核心模块。阻断器同时带对照组（直接 import 被阻断包必须失败），否则「导入成功」
   可能只是阻断器根本没生效。

判据只认「依赖方向」这一件事，不检查提示词/内容是否在别处——那些留在 Hertz 内容应用。
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

#: 被禁的方向：通用 AI 适配器 → 内容业务。
FORBIDDEN_PREFIXES = ("backend.pipeline", "backend.monoline")

#: 行为判据要导入的 AI 核心模块（全部应能在阻断器下导入成功）。
AI_MODULES = [
    "backend.ai",
    "backend.ai.router",
    "backend.ai.registry",
    "backend.ai.ports",
    "backend.ai.text",
    "backend.ai.providers.edge_tts",
    "backend.ai.providers.openai_compat",
]

_BOOTSTRAP = """
import importlib, sys

BLOCKED = {blocked!r}

class _Blocker:
    def find_spec(self, fullname, path=None, target=None):
        for prefix in BLOCKED:
            if fullname == prefix or fullname.startswith(prefix + "."):
                raise ImportError(f"AI 适配器不许依赖 {{fullname}}（D-238）")
        return None

sys.meta_path.insert(0, _Blocker())

for name in {modules!r}:
    importlib.import_module(name)

# 对照组：阻断器必须真的拦得住，否则上面的 import 只是没被检查。
try:
    importlib.import_module("backend.pipeline")
except ImportError:
    print("OK")
else:
    raise SystemExit("阻断器没生效：backend.pipeline 竟然能导入")
"""


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.add(node.module)
    return out


def test_ai_layer_never_imports_pipeline_or_monoline() -> None:
    offenders: list[str] = []
    for path in sorted((ROOT / "backend" / "ai").rglob("*.py")):
        for module in _imported_modules(path):
            if any(module == p or module.startswith(p + ".") for p in FORBIDDEN_PREFIXES):
                offenders.append(f"{path.relative_to(ROOT).as_posix()} → {module}")

    assert not offenders, f"backend/ai 仍在反向依赖内容业务（D-238）：{offenders}"


def _run_bootstrap() -> subprocess.CompletedProcess[str]:
    script = _BOOTSTRAP.format(blocked=FORBIDDEN_PREFIXES, modules=AI_MODULES)
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_ai_layer_imports_with_content_modules_blocked() -> None:
    result = _run_bootstrap()

    assert result.returncode == 0, (
        "backend.ai 在阻断内容业务模块的解释器里导不进来——AI 底座还挂着内容依赖：\n"
        f"{result.stderr[-2000:]}"
    )
    assert result.stdout.strip().endswith("OK")


def test_blocker_bites() -> None:
    """正向对照：被阻断的模块真的导不进来。"""
    script = _BOOTSTRAP.format(blocked=FORBIDDEN_PREFIXES, modules=["backend.monoline"])
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert result.returncode != 0
    assert "ImportError" in result.stderr or "不许依赖" in result.stderr


@pytest.mark.asyncio
async def test_registry_wires_content_ports_into_task_router(client) -> None:
    """组合根真的把内容端口接到 TaskRouter 上——只定义端口而不接线等于没做。

    用 `client` 夹具走真实启动路径（lifespan → ServiceRegistry.initialize），
    再核对三个端口指向的正是内容侧实现。
    """
    from backend.factory.registry import ServiceRegistry
    from backend.monoline.display_text import tidy
    from backend.monoline.kokoro_provider import KokoroProvider
    from backend.pipeline.insights import ai_prompt_suffix

    ai = ServiceRegistry.get().ai
    assert ai is not None
    assert ai._insight_suffix_provider is ai_prompt_suffix
    assert ai._tidy_title is tidy
    assert ai._tts_providers.get("kokoro") is KokoroProvider
