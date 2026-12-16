"""平台与内容业务的**依赖方向**判据。

这是 `docs/specs/2026-11-01-hertz-platform-refactor.md` §6.1 那条禁令的落地形态：
「SDK 与 Hub 不得 import 任何业务领域模块」。禁令不能只写在文档里——本仓吃过
「注释写意图、代码写事实」的亏（AGENTS.md §3.3），所以这里用两种手段各守一边：

1. **行为**：在一个装好 import 阻断器的子解释器里真的 import `backend.hub`。
   只要它（或它依赖的任何模块）碰了 Pipeline / Monoline / 采集 / 发布 / 数据库，
   这一步会当场 ImportError。这不是源码扫描，拦截发生在 import 机制里。
2. **结构**：业务模块里不许出现 `backend.hub` 的 import（方向反过来）。
   这一侧的行为版测试做不出来（删掉 Hub 再 import 业务是一种自指），所以用 AST 扫描，
   并且**明确写下它只是结构守卫**。

阻断器本身带对照组：同一次运行里 import 一个已知的业务模块必须失败。没有这一条，
「Hub 导入成功」可能只是阻断器压根没装上的静默结果（本仓被这种假绿坑过两次）。
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: Hub 不许碰的模块前缀：内容业务、采集、发布、领域模型、调度装配。
BLOCKED_PREFIXES = [
    "backend.pipeline",
    "backend.monoline",
    "backend.download",
    "backend.library",
    "backend.orchestration",
    "backend.integrations",
    "backend.models",
    "backend.factory",
    "backend.routers",
    "backend.ai",
    # 数据所有权：Hub 不碰任何 ORM / 迁移（spec §5.1）。
    "sqlalchemy",
    "alembic",
]

#: 平台包的全部模块。新增文件要加进这里，否则它不被这条判据覆盖。
PLATFORM_MODULES = [
    "backend.hub",
    "backend.hub.contract",
    "backend.hub.client",
    "backend.hub.service",
    "backend.hub.pairing",
    "backend.hub.audit",
]

_BOOTSTRAP = """
import importlib, sys

BLOCKED = {blocked!r}

class _Blocker:
    def find_spec(self, fullname, path=None, target=None):
        for prefix in BLOCKED:
            if fullname == prefix or fullname.startswith(prefix + "."):
                raise ImportError(f"平台包不许依赖 {{fullname}}（依赖禁令见 docs/HUB.md）")
        return None

sys.meta_path.insert(0, _Blocker())

for name in {modules!r}:
    importlib.import_module(name)

# 对照组：阻断器必须抓得住一个已知的业务模块，否则上面那些 import 只是没被检查。
try:
    importlib.import_module("backend.pipeline")
except ImportError:
    print("OK")
else:
    raise SystemExit("阻断器没生效：backend.pipeline 竟然能导入")
"""


def _run_bootstrap(modules: list[str]) -> subprocess.CompletedProcess[str]:
    script = _BOOTSTRAP.format(blocked=BLOCKED_PREFIXES, modules=modules)
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_hub_imports_without_any_business_module() -> None:
    result = _run_bootstrap(PLATFORM_MODULES)

    assert result.returncode == 0, (
        "backend.hub 在业务模块被阻断的解释器里导不进来——平台包反向依赖了业务代码：\n"
        f"{result.stderr[-2000:]}"
    )
    assert result.stdout.strip().endswith("OK")


def test_blocker_actually_bites() -> None:
    """正向对照：被阻断的模块**真的**导不进来。

    没有这一条，上面那条「导入成功」在阻断器写错时依然会绿——空结果不等于不存在。
    """
    result = _run_bootstrap(["backend.pipeline.steps"])

    assert result.returncode != 0
    assert "ImportError" in result.stderr or "平台包不许依赖" in result.stderr


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.add(node.module)
    return out


def test_no_business_module_imports_the_hub() -> None:
    """反方向：业务代码不许把 Hub 当依赖。

    允许的只有两处，都是**组合面**而不是业务面：登记路由的 `routers/__init__.py`
    与 Hub 自己的适配路由 `routers/hub.py`。这条是**结构**守卫，不是行为测试——
    理由写在模块 docstring 里。
    """
    allowed = {"backend/routers/__init__.py", "backend/routers/hub.py"}
    offenders: list[str] = []
    for path in sorted((ROOT / "backend").rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("backend/hub/") or rel in allowed:
            continue
        modules = _imported_modules(path)
        if any(m == "backend.hub" or m.startswith("backend.hub.") for m in modules):
            offenders.append(rel)

    assert not offenders, f"这些业务模块 import 了 Hub（方向反了）：{offenders}"


def test_every_reason_code_has_a_translation() -> None:
    """每个 reason 码都要有中英文案。

    前端对查不到的码会**原样显示码**（这是刻意的兜底，比渲染空白好），所以缺文案
    不会报错、只会让界面冒出一串 `arborist_http_error`。这条把它变成红的。
    """
    from backend.hub.contract import REASON_CODES

    for lang in ("zh", "en"):
        catalog = json.loads(
            (ROOT / f"frontend/src/i18n/{lang}.json").read_text(encoding="utf-8")
        )
        reasons = catalog["hub"]["reason"]
        missing = sorted(REASON_CODES - set(reasons))
        assert not missing, f"{lang}.json 缺这些 reason 码的文案：{missing}"


def test_hub_never_manages_processes() -> None:
    """Hub 不是 supervisor：不许 spawn、不许杀进程、不许读 pid。

    「顺手加个启动按钮」是很自然的下一步，但那是 M4 的事（配对 + allowlist + 审计），
    而且执行者必须是 Arborist——Hub 一旦自己 spawn，就有了第二套 supervisor，
    spec §10 把「两套 supervisor」列为中高风险。
    """
    forbidden_imports = {"subprocess", "psutil", "signal"}
    # 文本层只认明确的进程操作：`run(` 这种宽泛写法会误伤将来的普通函数名
    forbidden_text = ("Popen", "os.kill", "killpg", "subprocess.run", "check_output")
    offenders: list[str] = []
    for path in sorted((ROOT / "backend/hub").rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.add(node.module.split(".")[0])
        hits = sorted(names & forbidden_imports)
        if hits:
            offenders.append(f"{rel} → import {hits}")
        text_hits = [n for n in forbidden_text if n in text]
        if text_hits:
            offenders.append(f"{rel} → 文本 {text_hits}")

    assert not offenders, f"Hub 里出现了进程管理痕迹（越权成 supervisor）：{offenders}"


def test_hertz_own_manifest_capabilities_all_have_real_endpoints() -> None:
    """Hertz 自己的 app.toml 声明 [hertz] 能力 —— 且每个能力背后都有真实现（不自封）。

    「只声明做得到的事」：health → `/api/arbor/status`；ai-text → `/api/capabilities/ai-text`。
    段里也只许出现契约字段（contract / entry / capabilities）——不许塞业务配置或密钥。
    """
    import tomllib

    from backend.main import app

    doc = tomllib.loads((ROOT / "app.toml").read_text(encoding="utf-8"))
    hertz = doc.get("hertz")
    assert isinstance(hertz, dict), "Hertz 自己的 app.toml 缺 [hertz] 段"
    assert hertz.get("contract") == 1
    assert set(hertz) <= {"contract", "entry", "capabilities"}, "含契约之外的字段"
    capabilities = hertz.get("capabilities", [])
    assert "health" in capabilities
    assert "ai-text" in capabilities
    paths = app.openapi()["paths"]
    assert "/api/arbor/status" in paths
    assert "/api/capabilities/ai-text" in paths


def test_hub_route_is_wired_into_the_app() -> None:
    """组合根必须登记 Hub，否则这一整套就是死代码。"""
    from backend.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/hub/apps" in paths
    assert "/api/hub/apps/{name}/{action}" in paths


def test_contract_fixture_stays_inside_the_hub_vocabulary() -> None:
    """共享夹具是三方契约的锚点：它里面的 state/type 必须都是 Hub 认识的取值。

    Arborist 新增一种状态灯时，这条会先红——提醒同步 `contract.py` 与界面文案，
    而不是让前端在默认分支里把新状态画成一个看起来正常的灰点。
    """
    from backend.hub.contract import APP_TYPES, LIGHT_STATES

    payload = json.loads(
        (ROOT / "fixtures/platform/arbor-apps.json").read_text(encoding="utf-8")
    )

    bad_types = sorted({a["type"] for a in payload["apps"]} - APP_TYPES)
    bad_states = sorted({a["state"] for a in payload["apps"]} - LIGHT_STATES)
    assert not bad_types, f"夹具里的 type 不在 Hub 词汇表：{bad_types}"
    assert not bad_states, f"夹具里的 state 不在 Hub 词汇表：{bad_states}"


#: manifest 的必填规则——按 spec §4.2 抄成可执行的一条，用来验夹具本身没烂。
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _check_manifest(doc: dict) -> None:
    from backend.hub.contract import APP_TYPES

    assert _NAME_RE.match(doc["name"]), f"name 不合规：{doc['name']}"
    assert doc["type"] in APP_TYPES, f"type 不合规：{doc['type']}"
    if doc["type"] == "web":
        assert doc.get("start"), "web 类必须有 start"
        assert str(doc.get("url", "")).startswith(("http://", "https://")), "web 类必须有 url"
    else:
        assert doc.get("open"), f"{doc['type']} 类必须有 open"


def test_manifest_fixtures_cover_both_shapes_and_are_valid() -> None:
    """旧 manifest 与带 `[hertz]` 的 manifest 都必须留在仓里，且都是**合法**清单。

    「旧文件继续可解析」需要一份任何机器都能拿去跑的样本，而不是某台机器上的
    `~/Code/Ametrine/app.toml`。Arborist 侧的 vitest 读的是同两份文件。
    """
    import tomllib

    legacy = tomllib.loads(
        (ROOT / "fixtures/platform/app-legacy.toml").read_text(encoding="utf-8")
    )
    extended = tomllib.loads(
        (ROOT / "fixtures/platform/app-with-hertz.toml").read_text(encoding="utf-8")
    )

    _check_manifest(legacy)
    _check_manifest(extended)
    assert "hertz" not in legacy, "旧夹具必须保持没有 [hertz] 段"
    hertz = extended["hertz"]
    assert isinstance(hertz["contract"], int), "[hertz].contract 是整数版本，不是包版本"
    assert hertz["capabilities"] and all(isinstance(c, str) for c in hertz["capabilities"])
