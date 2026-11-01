# D-237 SDK 只放契约，三个消费者各一个垫片

- 日期：2026-11-01 · 状态：已采纳

## 结论

1. `@arborist/sdk`（`arborist/sdk/`）**只有**词汇表、四态结果、契约协商、manifest 校验器。
   零运行时依赖，**连 `fetch` 都不实现**——传输归应用自己选。
2. 它**不进根 pnpm workspace**，三个消费者各有一个 re-export 垫片用相对路径接源码。
3. `[hertz]` 段在**注册表解析清单时**校验（不是等消费方读的时候），坏清单一律变成解析错误。
4. 能力白名单区分「未知」与「预留」两种拒绝；错误串必须带 `app=` 与 `capability=`。

## 背景

- 这台机器上 `pnpm install` 跑不完：根 workspace 缺 metadata（`jsdom`），`arborist/` 缺
  tarball（`react-19.3.1`）。所以任何「加 workspace 成员 / 加 `link:` 依赖」的接法
  **都验证不了**——而验证不了的接法，等于没接。
- 两个消费者的技术栈确实是分开的：Hertz 侧装着 Electron 37，`arborist/` 是 Electron 45 +
  electron-vite，Axiforge 是 Tauri + 自己的 pnpm workspace。把 SDK 塞进任何一个的依赖图，
  都只为共享一个零依赖的纯函数包。
- Axiforge 自己已经在用「alias 指到源码」的做法（`@axiforge/core` → `packages/core/src`），
  说明源码直连在这个生态里不是异类。
- 规格要求「两个真实消费者验证」，但没要求消费者必须通过包管理器拿到它。

## 选项与取舍

| 选项 | 结论 | 为什么 |
|---|---|---|
| 根 workspace 成员 + `workspace:*` | 否决 | 安装验证不了；且把 Electron 45 与 electron-vite 拖进 Hertz 的依赖图，只为一个零依赖包 |
| `file:` / `link:` 依赖 | 否决 | 要跑 install；Axiforge 的 lockfile 会进入不一致状态（它的 CI 用 frozen-lockfile），比不接更坏 |
| 复制 SDK 源码进各仓 | 否决 | 三份会漂的真相；「唯一作者」当场就没了 |
| **每仓一个垫片，相对路径接源码** | **选中** | 零安装、零配置漂移；换回包引用只改垫片那一行 |
| 校验放在消费端（Hub） | 否决 | 坏清单会一直躺在注册表里，直到有人打开 Hub 才发现；而「成员列表里有个坏条目」本该在解析时就知道 |
| SDK 里给一个 `fetch` 实现 | 否决 | 浏览器、Tauri、Node 三种传输都合法；SDK 提供实现就替应用做了选择，还会把「必须起 HTTP」变成隐性前提 |

## 判据

- `arborist/sdk/tests/dependency-guard.test.ts` —— 运行时依赖必须为空；源码里只许相对 import；
  不许出现 `fetch(`/`child_process`/`fs.`/`localStorage`。
- `arborist/sdk/tests/manifest-validate.test.ts` —— 旧清单合法、未知能力被拒且点名、预留能力用
  专门原因码、深链无入口被拒、契约更新被拒。
- `arborist/tests/contract-fixture.test.ts` —— 坏清单在**注册表**这一层被拒；其它未知段仍不许渗进 Manifest。
- `arborist/tests/contract-fixture.test.ts::SDK 的消费面` —— 全仓只有 `src/shared/sdk.ts` 引 SDK 源码。
- `tests/test_hub_service.py` —— `[hertz]` 只转发声明过的（不伪造默认能力）、转发前做形状裁剪。
- `Axiforge:apps/web/src/shared/platform/arboristBridge.test.ts` —— 导入无 I/O、一次调用一次请求、
  超时与不可达分开、两种 Hub 状态下核心创作逐字节一致。

### 成对变异（都实测过，改坏→变红→改回）

| 变异 | 结果 |
|---|---|
| `isCapabilityId` 退回 `v in CAPABILITIES`（预留能力被判成未知） | 1 red |
| SDK 里加一行 `import type { ReactNode } from 'react'` | 1 red（依赖守卫） |
| 注册表删掉 `[hertz]` 校验 | 1 red |
| Hub 给没有 `[hertz]` 的成员伪造 `["health"]` | 1 red |
| Axiforge 桥接失败后重试一次 | 1 red |

## 代价

- **三个垫片是过渡形态**：仓一搬就断（相对路径）。三处都写了替换方式（`export * from '@arborist/sdk'`），
  且有判据防止有人在别处再抄一条路径。
- **SDK 不在 `pnpm -r typecheck` 覆盖范围**：它的类型检查得单独跑；测试靠
  `arborist/vitest.config.ts` 的 include 兜住（一条门禁跑 69 条），避免「这次没动它」被跳过。
- **能力词表只有 TS 一处**：Python 侧只做形状约束，Hub 无法在服务端预判某个能力是否合法——
  只能信注册表。这是刻意的：两处词表一定漂，而漂的时候没人会发现。
- **`[hertz]` 成为 AppView 的一部分**：`/api/apps` 的响应长大了。遵守「只加不改」，
  没有 `[hertz]` 的成员该字段为 `undefined`，消费方必须容忍（判据在 arborist 的夹具测试里）。

## 相关

- 总体规格：[`specs/2026-11-01-hertz-platform-refactor.md`](../specs/2026-11-01-hertz-platform-refactor.md)（§4.3、§4.5、§7 M2）
- Hub 的契约与边界：[`HUB.md`](../HUB.md) §3.3
- 上一期决策：[`D-236-hub-is-a-control-plane.md`](D-236-hub-is-a-control-plane.md)
