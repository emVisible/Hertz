# D-236 Hub 是控制面，不是运行时

- 日期：2026-11-01 · 状态：已采纳

## 结论

平台化第一期（spec M0+M1）定下三条：

1. **Hub 是 `backend/hub/` 逻辑模块**，只读消费 Arborist 的 `/api/apps`、只派发一个白名单动作（`open`）。
   它不是新进程、不拥有应用、不碰任何应用的数据库。
2. **`arborist/` 源码进仓，但不并入根 pnpm workspace**：它保留自己的 lockfile、自己的 Electron
   大版本与自己的发布节奏，作为一道**独立门禁**验证。
3. **`/api/hub` 用「能力派发」语义**：HTTP 永远 200，结果在 body 的四态判别联合里
   （`ok / degraded / unavailable / error`）。M4 的配对鉴权是例外——那是 HTTP 层的拒绝。

## 背景

触发它的都是可核对的事实，不是判断：

- 总体规格已评审点单（`docs/specs/2026-11-01-hertz-platform-refactor.md`），且明确
  「评审通过后只先做 M0+M1，不得同时铺开 SDK / AI / 权限 / 模板 / 联动」。
- Arborist 0.2.0 已经有 `/api/apps`、`X-Arbor: 1` 防线、三类成员的运行态与
  `/api/arbor/status` 冻结契约（`arborist/docs/arbor-status.md`）。Hertz 侧此前**没有任何**
  应用注册概念——`backend/factory/registry.py` 是服务装配，不是应用注册表。
- 前端**不能**直连 Arborist：`/api/*` 要求自定义头 `X-Arbor`，跨源发自定义头会触发 CORS 预检，
  而 Arborist **永不批准预检**（这条防线不可拆，`arborist/HANDOFF.md` 决策 8）。
  也就是说浏览器侧无论如何都需要一个同源代理。
- `arborist/` 的依赖装不进根 workspace：`pnpm install` 会一路向上找到根
  `pnpm-workspace.yaml` 并把这次安装当成「装 Hertz 工作区」，结果 `arborist/node_modules`
  一直是空的，而报错形状是「vitest 找不到」——与真正的原因隔着两层。

## 选项与取舍

| 选项 | 结论 | 为什么 |
|---|---|---|
| 前端直连 `127.0.0.1:8790` | 否决 | CORS 预检永远过不去；且要把 403 纯文本、202 空体、超时这几类形态塞进浏览器 |
| 后端代理 + 派发（选中） | **选中** | 一次实现：放行头、脱敏、白名单都只有一处；界面只消费四态 |
| 把 arborist 并入根 workspace | 否决 | Electron 45 vs 37、独立 lockfile、独立发布；M1 无共享依赖可复用，合并只换来互相牵制 |
| Hub 端点编成 404/503 | 否决 | 客户端只剩一段人类可读英文，拿不到原因码；界面是双语的，文案必须前端按码取 |
| Hub 直接读 `~/.arborist` 配置与 pid 文件 | 否决 | 那是 Arborist 的内部状态；读它等于把两份真相焊在一起，Arborist 改布局就崩 |
| 给 Hub 加「启动/停止」按钮 | 否决（延后） | 写能力要与配对凭据、allowlist、审计、撤销一起交付（spec M4）；先开口子等于无鉴权 RPC |

取舍里最容易被质疑的一条是「200 + body」。它的代价真实存在：`curl` 看不出失败、
日志里一律是 2xx。换来的是**四态在类型上不可混淆**——`unavailable` 不会被某个 `if (res.ok)`
悄悄当成空结果，而这正是这类桥接最常见的坏形状（spec §4.3 最后一段）。

## 判据

- `tests/test_hub_client.py` —— 真 uvicorn 的 Arborist 替身：缺 `X-Arbor` 头得到 403 纯文本、
  动作端点 202 空体、连接被拒与超时**分开**、一次调用只发一次请求、非回环地址在发请求前拒绝。
- `tests/test_hub_service.py` —— 映射层：整份响应序列化后不含 `/Users`、单条坏成员只降级不连坐、
  `apps` 不是数组时报 `error` 而不是空列表、未声明动作零外呼。
- `tests/test_hub_api.py` —— 端到端：Hub 不可达时 `/api/hub/apps` 回 `unavailable` 且
  **同一次会话里** `/api/health` 照常 200（内容应用不受影响）。
- `tests/test_platform_boundaries.py` —— 在装好 import 阻断器的子解释器里 import `backend.hub`；
  阻断器带对照组（`backend.pipeline` 必须导不进来），否则「导入成功」可能只是阻断器没装上。
- `frontend/src/pages/hub/HubPage.test.tsx` —— 三态各自说得清；不可达**不许**渲染成空列表。
- `tests/test_platform_boundaries.py` 另守两条「越权」：Hub 里不许出现进程管理依赖（它一旦
  spawn 就成了第二套 supervisor），以及每个 reason 码都必须有中英文案（否则界面冒出裸码）。
- `arborist/tests/contract-fixture.test.ts` —— 旧 manifest 与带 `[hertz]` 的 manifest 都能解析，
  且 `/api/apps` 夹具的 `type`/`state` 都在冻结词汇表里。

### 成对变异（都实测过，改坏→变红→改回）

| 变异 | 结果 |
|---|---|
| `client.py` 去掉 `X-Arbor` 请求头 | 6 red（`test_hub_client.py`） |
| `service.py` 透传 `icon` 与完整 `repoDir` | 2 red |
| `service.py` 删掉动作白名单判断 | 4 red（含 3 条参数化 API） |
| `service.py` 加一行 `from backend.pipeline import steps` | 1 red（行为级 import 阻断） |
| `client.py` 失败重试到 3 次 | 2 red |
| `HubPage.tsx` 不可达时渲染空列表 | 2 red |
| `HubPage.tsx` 吞掉派发失败（不 toast） | 1 red |
| `registry.ts` 改为拒绝 `[hertz]` 段 | 2 red（arborist） |
| 从 `zh.json` 删掉一个 reason 文案 | 1 red（文案完整性） |
| `client.py` 加一行 `import subprocess` | 1 red（Hub 不是 supervisor） |

## 代价

- **多一跳本机 HTTP**（~1ms），以及 Arborist 不可达时一次最长 `hub_timeout_ms` 的等待。
  不设重试是刻意的：Hub 的职责是「显示不可用」，不是替对端兜底。
- **`arborist/` 不在根 workspace**：`pnpm -r typecheck` 不覆盖它，必须单独跑；
  首次需要 `ELECTRON_SKIP_BINARY_DOWNLOAD=1 pnpm install --ignore-workspace`
  （`--ignore-workspace` 不能省，理由见上）。M2 抽 SDK 时若确实需要共享依赖，再重新评估。
- **两套语义并存**：M1 的派生语义（200 + body）与 M4 的鉴权语义（401/403）会在同一组端点里
  共存，`docs/HUB.md` §3 已写明分界；改的人必须先看那段。
- **`contract.py` 与 `api/hub.ts` 是同一份形状的两处实现**：改一侧不改另一侧，会出现
  「后端说 unavailable、前端当空列表」这种静默退化。两侧的判据都钉了四态，但**没有**自动
  跨语言校验——这是 M2 最小 SDK 要解决的事。
- **本机验证的边界**：Arborist 三件套是用迁移恢复点（`/Users/young/Code/Arborist`）的依赖树
  跑的（`node_modules` 软链），因为这台机器上新装 `arborist/` 的依赖拿不到完整的 tarball。
  换机器验收时按 `docs/HUB.md` §6 的两条命令重跑一遍三件套。

## 相关

- 总体规格：[`specs/2026-11-01-hertz-platform-refactor.md`](../specs/2026-11-01-hertz-platform-refactor.md)
- Hub 的契约与边界：[`HUB.md`](../HUB.md)
- manifest 规范与状态契约：[`../../arborist/docs/app-toml.md`](../../arborist/docs/app-toml.md)、
  [`../../arborist/docs/arbor-status.md`](../../arborist/docs/arbor-status.md)
