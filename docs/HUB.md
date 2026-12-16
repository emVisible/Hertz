# HUB.md —— 平台 Hub 的边界与契约

- 日期：2026-11-01 · 状态：M1 + M2 + M3 提供方已交付（M3 消费方未实装；M4–M6 未开始）
- 本文权威于：**Hub 的职责边界、`/api/hub` 端点语义、不可达时的行为、M1 明确不做的事**
- 上游：总体规格 [`specs/2026-11-01-hertz-platform-refactor.md`](specs/2026-11-01-hertz-platform-refactor.md)（本文不复制它的取舍，只链）
- 为什么这么选：`decisions/D-236-hub-is-a-control-plane.md`、`decisions/D-239-ai-text-capability-and-consumer-reality.md`
- 共享能力契约（`ai-text`）：[`CAPABILITIES.md`](CAPABILITIES.md)

## 1. 一句话

**Hub 是控制面，不是运行时。** 它读 Arborist 的注册表与状态、派发显式动作；
它不拥有应用进程，不碰应用数据，也不是任何应用启动的前提。

四个名字不要混用（spec §1.1）：

| 名字 | 指什么 | 代码在哪 |
|---|---|---|
| Hertz 内容应用 | 采集/制作/审核/发布/Studio/Monoline/MD Studio 及其后端 | `backend/{pipeline,monoline,…}`、`frontend/src/pages/*` |
| Hertz Hub | 应用列表、状态、入口、授权 | `backend/hub/`、`backend/routers/hub.py`、`frontend/src/pages/hub/` |
| Arborist Lifecycle | 进程生命周期、运行态探测、日志（系统 companion） | `arborist/`（独立进程、独立发布） |
| Arborist SDK | 版本化契约与校验器（零运行时依赖） | `arborist/sdk/`（`@arborist/sdk`） |

## 2. 职责边界

| Hub 负责 | Hub 明确不负责 |
|---|---|
| 显示 Arborist 已注册的成员、状态、入口 | 启动/停止成员进程（只有 `open` 这一个动作） |
| 派发白名单动作并回报结果 | 复制 PID、日志、进程状态（唯一真相源是 Arborist） |
| 把「读不到」如实报成 `unavailable` | 猜端口、自动重试、降级成空列表 |
| 记住用户自己的授权元数据（M4） | 保存任何应用业务数据、建跨应用业务表 |

依赖禁令（判据在 `tests/test_platform_boundaries.py`）：

- `backend/hub/**` **不许** import Pipeline / Monoline / 采集 / 发布 / 领域模型 / 调度装配，
  也不许 import `sqlalchemy`、`alembic`。
- 反方向同样不许：业务模块不得 import `backend.hub`。仅两处例外，都在组合面上——
  `backend/routers/__init__.py`（登记路由）与 `backend/routers/hub.py`（Hub 自己的适配路由）。

## 3. 端点契约

两个端点，都是**能力派发语义**：HTTP 层面永远 200，结果在 body 的 `status` 里。

```
GET  /api/hub/apps
POST /api/hub/apps/{name}/{action}     # action 目前只允许 open
```

```jsonc
// 读到了
{ "status": "ok", "value": { /* HubSnapshot */ } }
// 读到一部分（有成员字段认不出）
{ "status": "degraded", "value": { … }, "reason": "arborist_partial", "detail": "1 个成员状态无法解析" }
// 能力不在（Arborist 没跑 / Hub 被关）
{ "status": "unavailable", "reason": "arborist_unreachable", "detail": "ConnectError" }
// 对端在跑但拒绝或答复不可信
{ "status": "error", "reason": "arborist_forbidden", "detail": "HTTP 403" }
```

**为什么不编成 404/503**：Hub 要回答的是「这项能力现在能不能用、为什么不能用」，
不是「这个资源存不存在」。编成状态码后客户端只剩一段人类可读的英文，拿不到机器可读的
原因码——而这套界面是双语的，文案必须由前端按码取。**M4 的鉴权失败是例外**：配对凭据与
撤销属于 HTTP 层的拒绝（401/403），不该进入派发语义。

`value`（`HubSnapshot`）：

| 字段 | 含义 |
|---|---|
| `contract` | manifest 契约版本（整数，spec §4.5） |
| `source` | `{name: "arborist", base_url}`——读的是谁 |
| `apps[]` | `name / title / type / state / url / line / is_self` |
| `manifest_errors[]` | `{app: 目录名, message}`——**只留目录名，不留绝对路径** |
| `unregistered_count` | roots 下没有 `app.toml` 的目录数 |
| `totals` | `{apps, running}` |

### 3.1 reason 码

稳定、机器可读；前端按码取文案，查不到就**原样显示码**（绝不渲染成空白）。

| 码 | 何时 |
|---|---|
| `hub_disabled` | `hub_enabled=false` |
| `arborist_unreachable` | 连接被拒 / 传输层故障（**正常状态**，不是异常） |
| `arborist_timeout` | 超过 `hub_timeout_ms` 没应答 |
| `arborist_forbidden` | 403：对端活着，是我们缺 `X-Arbor` 头——Hertz 侧缺陷 |
| `arborist_http_error` | 其他 4xx/5xx |
| `arborist_malformed` | 响应不是 JSON、顶层不是对象、`apps` 不是数组 |
| `arborist_not_loopback` | 配置的地址不是本机回环，**发请求前**就拒绝 |
| `arborist_partial` | 有成员字段认不出，其余照常显示 |
| `app_unknown` | Arborist 回 404 |
| `app_invalid_id` | 成员 ID 不合 `^[a-z0-9][a-z0-9-]*$`（拼进 URL 前必须校验） |
| `action_not_allowed` | 动作不在白名单，**一个请求都不发出去** |

### 3.3 `[hertz]` 段与 SDK（M2）

manifest 的扩展段由 `@arborist/sdk` 定义与校验（`arborist/sdk/src/contract.ts`）：

```toml
[hertz]
contract = 1                 # 整数，只增不改；> 平台支持版本会被拒绝
entry = "/studio/projects"   # 应用内绝对路径；声明 deep-link 就必须给
capabilities = ["health", "deep-link"]
```

| 规则 | 为什么 |
|---|---|
| 没有 `[hertz]` 段是**合法状态**，只登记不增强 | 旧清单一律不许因为平台化失效（spec §4.2） |
| 能力只能从**已接受**清单里挑（当前 `health` / `deep-link` / `ai-text`） | 声明做不到的事比不声明更坏：界面会告诉用户那项能力在 |
| `notify` / `files` 是**预留**，声明它们用专门的原因码拒绝 | 「还没做」和「你写错了」是两件事，排查方向不同 |
| 契约更旧仍可读、更新则拒绝 | 增量变更不该逼所有应用同步升级；未来字段读不懂就该说不懂 |
| 错误必须带 `app=` 与 `capability=` | 成员多了以后，「capability 不合法」这种没有主语的错误等于没说 |

校验发生在**注册表解析清单时**（`arborist/src/main/core/registry.ts`）：坏清单让该成员
以解析错误出现，而不是被静默忽略。解析出的段随 `AppView.hertz` 走到 Hub，
在 `/hub` 页显示为能力徽标——**声明有可见的后果**，否则「扩展」只是纸面功夫。

`ai-text` 是 M3 落地的第一个共享业务能力：Hertz 在自己的 `app.toml` 里声明它
（提供方），端点 `POST /api/capabilities/ai-text`；契约与故障分类见 [`CAPABILITIES.md`](CAPABILITIES.md)。
**Hub 不代理执行能力**——它只展示声明；能力调用走提供方的公开契约（D-239）。

SDK 的消费面只有三个，都通过一个垫片（`export * from '@arborist/sdk'` 的过渡形态）接通：
`arborist/src/shared/sdk.ts`、`frontend/src/core/arboristSdk.ts`、
`Axiforge:apps/web/src/shared/platform/arboristSdk.ts`。为什么不是包依赖见 D-237。

## 4. 配置

| 键（`Settings`） | 默认 | 说明 |
|---|---|---|
| `hub_enabled` | `true` | 关掉后只有本页显示不可用，内容业务不受影响 |
| `hub_arborist_url` | `http://127.0.0.1:8790` | 与 `~/.arborist/config.toml` 的 `port` 对齐；写错显示「不可达」，不做端口探测 |
| `hub_timeout_ms` | `1200` | 单次调用预算；**一次调用只发一次请求**，没有重试 |
| `hub_self_app` | `hertz` | 列表里标「当前应用」的成员 ID |

## 5. 行为约束（每条都有判据）

| 约束 | 判据 |
|---|---|
| 只连回环地址，误配在发请求前拒绝 | `tests/test_hub_client.py::test_non_loopback_target_is_refused_before_any_request` |
| 代理旁路走唯一作者 `client_kwargs()`，不许自己再判一次 | `tests/test_proxy_authority.py`（连字面量都不许出现，注释也算） |
| 一次调用只发一次请求（无重试风暴） | `tests/test_hub_client.py::test_http_500_is_error_and_attempted_exactly_once` |
| 「没开」与「拒绝」与「慢」三件事不混 | 同上文件的 unreachable / forbidden / timeout 三条 |
| 不转发本机绝对路径与成员图标 | `tests/test_hub_service.py::test_snapshot_never_forwards_absolute_paths` |
| 一条坏成员不连坐整张列表 | `tests/test_hub_service.py::test_one_bad_member_degrades_instead_of_emptying_the_list` |
| 未声明动作零外呼 | `tests/test_hub_api.py::test_undeclared_action_never_leaves_the_process` |
| Arborist 不可达时内容应用照常工作 | `tests/test_hub_api.py::test_arborist_down_reports_unavailable_and_content_app_still_works` |
| Hub 不 import 业务模块（行为级） | `tests/test_platform_boundaries.py::test_hub_imports_without_any_business_module` |
| Hub 不许管进程（`subprocess`/`psutil`/`signal`/`Popen`） | `tests/test_platform_boundaries.py::test_hub_never_manages_processes` |
| 每个 reason 码都有中英文案 | `tests/test_platform_boundaries.py::test_every_reason_code_has_a_translation` |
| 三态界面各自说得清 | `frontend/src/pages/hub/HubPage.test.tsx` |
| 旧 manifest 与 `[hertz]` 清单都能解析 | `arborist/tests/contract-fixture.test.ts` |
| 坏清单被**拒绝**且错误点名 app / capability | SDK `tests/manifest-validate.test.ts` + `arborist/tests/contract-fixture.test.ts` |
| `[hertz]` 只转发已声明的，不伪造默认能力 | `tests/test_hub_service.py::test_platform_section_is_forwarded_for_enhanced_members_only` |
| Hub 快照不转发 manifest 里的密钥字段 | `tests/test_hub_service.py::test_snapshot_never_forwards_secret_fields_from_manifest` |
| 转发不信任：非字符串/超长/非法路由裁掉 | `tests/test_hub_service.py::test_platform_section_shape_is_bounded` |
| SDK 零运行时依赖、无桌面框架/业务 import | SDK `tests/dependency-guard.test.ts` |
| 应用侧桥接不阻断启动、不重试、不影响核心创作 | `Axiforge:apps/web/src/shared/platform/arboristBridge.test.ts` |
| Hertz 声明 `health` / `ai-text` 且端点真实存在 | `tests/test_platform_boundaries.py::test_hertz_own_manifest_capabilities_all_have_real_endpoints` |
| `ai-text` 五类故障结果不混、错误脱敏、超时强制 | `tests/test_ai_text_capability.py`（16 条）+ SDK `arborist/sdk/tests/ai-text-contract.test.ts`（17 条） |

## 6. Arborist 源码归属与门禁

Arborist 源码已迁入 `arborist/`（基线提交 `820d79b`），原 `/Users/young/Code/Arborist`
保留为迁移恢复点。

**它不加入根 pnpm workspace**：独立 lockfile、独立 Electron 大版本、独立发布节奏。
把它并进来只会让两边的依赖与发版互相牵制，而 M1 没有任何共享依赖需要复用
（理由与代价见 D-236）。所以它是一道**独立门禁**：

```bash
cd arborist
ELECTRON_SKIP_BINARY_DOWNLOAD=1 pnpm install --ignore-workspace   # 首次
pnpm typecheck && pnpm test && pnpm build
```

`pnpm test` 同时跑 Lifecycle（`tests/`）与 SDK（`sdk/tests/`）——**一条门禁**，
因为分开跑时 SDK 最容易以「这次没动它」为由被跳过，然后悄悄烂掉。
SDK 自己也有 `pnpm typecheck / test`（装好依赖后可用）。

`--ignore-workspace` 不能省：根目录有 `pnpm-workspace.yaml`，pnpm 会一路向上找到它，
把这次 install 当成「装 Hertz 工作区」，于是 `arborist/node_modules` 一直是空的——
而报错形状是「vitest 找不到」，与真正的原因隔着两层。

## 7. 明确没做（别当成缺陷）

- **没有消费者实装的能力**：M3 只交付了提供方（Hertz `ai-text`）与契约/SDK 解析器，
  没有真实消费者调用它。Axiforge 已按 ADR-031 不接 AI（2026-11-25），不强行恢复；
  M3 的消费方验收不适用、未实现（D-239）。`notify` / `files` 仍是预留词。
- **Hub 不代应用执行能力**：`/api/hub` 只有 `open` 这一个派发动作；能力调用走提供方
  自己的公开端点（例如 `POST /api/capabilities/ai-text`），不经过 Hub 代理。
  M4 才交付跨应用动作的配对、allowlist 与审计。
- **没有配对与鉴权**：动作只有 `open`，且只靠 Arborist 既有的 `X-Arbor` 与本进程白名单。
- **SDK 不是包依赖**：三个消费者各有一个垫片文件用相对路径接源码（D-237）。等能正常
  `pnpm install` 或有了私有 registry，改三行即可。
- **没有中央事件总线、统一账号、跨应用搜索**：第一期明确不做（spec §7）。
- **Hub 不是独立应用**：它是 Hertz 内的逻辑模块（`/hub` 路由），不是单独进程。

## 8. 相关

- 端点清单：[`API_INVENTORY.md`](API_INVENTORY.md)（生成物）
- 为什么这么取舍：[`decisions/D-236-hub-is-a-control-plane.md`](decisions/D-236-hub-is-a-control-plane.md)
- SDK 的边界与消费方式：[`decisions/D-237-sdk-boundary-and-source-consumption.md`](decisions/D-237-sdk-boundary-and-source-consumption.md)
- `ai-text` 能力落点与 Axiforge 偏差：[`decisions/D-239-ai-text-capability-and-consumer-reality.md`](decisions/D-239-ai-text-capability-and-consumer-reality.md)
- 共享能力契约：[`CAPABILITIES.md`](CAPABILITIES.md)
- manifest 规范：[`../arborist/docs/app-toml.md`](../arborist/docs/app-toml.md)
- 成员状态契约：[`../arborist/docs/arbor-status.md`](../arborist/docs/arbor-status.md)
