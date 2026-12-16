# app.toml — 清单规范

每个想被 Arborist 管理的 app，放一份 `app.toml` 作为**显式清单**——Arborist 不做目录扫描推断。注册成本 30 秒，零误判。

两个住处，按 app 的形态选：

| 住处 | 用于 |
|---|---|
| `<repo>/app.toml` | 有源码仓的成员（三类都行） |
| `~/.arborist/members/<name>/app.toml` | 本机 `/Applications` 里装着、但源码仓不在这台机器的 app（只适合 `app` / `menubar`，见文末「清单目录」） |

清单目录也要先被登记成一个 root（`config.toml` 的 `roots` 里加 `"~/.arborist/members"`）——发现机制本来就只认「root 的第一层子目录里有 `app.toml`」，多一个住处不需要任何特殊代码路径。

## 字段

| 字段 | 类型 | 适用 | 必填 | 含义 |
|---|---|---|---|---|
| `name` | string | 全部 | ✅ | 唯一 id，小写。用于 pid 文件、日志、状态目录命名 |
| `title` | string | 全部 | — | 显示名，缺省用 `name` |
| `type` | enum | 全部 | ✅ | `web` / `app` / `menubar` |
| `start` | string | web | ✅ | 启动命令，工作目录为 repo 根 |
| `url` | string | web | ✅ | 服务地址，就绪后在默认浏览器打开 |
| `ready` | string | web | — | 就绪探测，缺省 `http:/` |
| `start_timeout_ms` | number | web | — | 启动就绪预算（毫秒，≥1000），缺省 60000。冷启动慢的成员按实测调大 |
| `branch` | string | web | — | 限定启动分支（产品模式纪律），缺省不检查 |
| `open` | string | app / menubar | ✅ | 传给 `open -a` 的应用名或 bundle id |
| `login` | bool | menubar | — | 由 Arborist 统一管理 login item |
| `icon` | string | 全部 | — | 相对 repo 根的路径，建议 128px PNG |
| `notes` | string | 全部 | — | 自由文本备注 |

## 平台增强 `[hertz]`（可选）

没有这一段**完全合法**：只登记，不增强。写了的成员会被平台（Hertz 的 `/hub` 页）显示能力徽标，并拿到入口。段内规则由 `sdk/src/contract.ts` 定义，**解析时就校验**——写错了该成员直接进注册表的 `errors[]`，不会被静默忽略。

| 字段 | 类型 | 必填 | 含义 |
|---|---|---|---|
| `contract` | 整数 | ✅ | 契约版本，从 1 开始，只增不改。**低于平台当前版本仍可读**（增量变更不逼成员升级）；高于则拒绝——读不懂的未来字段不该被假装能用 |
| `entry` | string | 条件 | 应用内绝对路径（`/studio/projects`）。声明 `deep-link` 时必填：没有入口的深链无处可去 |
| `capabilities` | string[] | — | 已实现且通过一致性测试的能力。**只能取已接受的取值**：`health` / `deep-link` / `ai-text` / `actions` |

三条判定规则，都是踩过教训后的形状：

- **只声明做得到的事**。声明平台没接受的能力（含还没做的 `notify` / `files`）会被拒，且错误里点名 `app=` 与 `capability=`——界面告诉用户「这项能力在」而它没实现，比不声明坏得多。`ai-text` 自 M3 起被接受：它表示**提供**共享文本生成能力（`POST /api/capabilities/ai-text`），不是想调用它。`actions` 自 M4 起被接受：它表示**提供**受控动作端点（执行器，如 Arborist 的 `POST /api/apps/{name}/{action}`），Hub 的 action allowlist 会校验它；它不要求应用常驻 HTTP 端口，多数成员不需要声明。
- **未注册 ≠ 报错**。没有 `[hertz]` 段的成员照常启动、照常探测，只是拿不到平台增强。
- **别在段里塞业务配置**。它是契约，不是成员的私有配置区；业务参数放成员自己的配置文件。

## 就绪探测 `ready`

就绪 ≠ 端口通。服务可能端口已 bind 但还在加载模型或建索引，必须等探测通过才开浏览器。

| 写法 | 语义 |
|---|---|
| `http:/healthz` | GET `url + /healthz`，2xx 即就绪（相对路径以 `url` 为基） |
| `http://127.0.0.1:9999/ready` | 绝对 URL，独立于 `url` |
| `tcp` | `url` 的端口可连接即就绪（最后手段） |

若 app 实现了 [`/api/arbor/status`](arbor-status.md)，优先采用其 `state`。

## 进程与停止

- `web` 启动时以**独立进程组**（pgid）detach 运行，Arborist 自身退出不影响服务。
- pgid 记录在 `~/.arborist/pids/<name>.pid`。
- 停止顺序：向整个进程组发 TERM（`npm run dev` → vite → node 的子树一并收掉），5 秒仍存活则 KILL。
- 状态灯只反映探测结果，不记录"是不是 Arborist 启动的"——因此 Arborist 重启后重新轮询即完成认领，无状态需迁移。

## 分支纪律（产品模式）

manifest 声明 `branch = "main"` 时，启动前检查 repo 当前 checkout：不在 main → 黄灯，拒绝启动，提示切回。开发在分支上进行，合并即发布。`app` / `menubar` 类通常指向已安装的 .app，不受此约束。

## 示例

**web — Ametrine**（本机实际在跑的一份，2026-10-26 实测）

```toml
name   = "ametrine"
title  = "Ametrine"
type   = "web"
start  = "./arborist-start.sh"
url    = "http://127.0.0.1:8000"
ready  = "http:/api/arbor/status"
start_timeout_ms = 180000
branch = "main"
icon   = "apps/frontend/public/favicon.png"
notes  = "本地优先 RAG 知识库。数据层缺席时契约回 degraded 并点名是谁"
```

`start_timeout_ms` 是实测出来的：Ametrine 冷启动要 75–120s（torch 导入），而缺省预算 60s ——
不声明的话每次启动都会先闪一条「启动超时」，再靠轮询自愈。慢成员按自己的实测值声明，别抬全局缺省。

`ready` 指到契约路径而不是首页，是为了堵掉降级链的一条假绿：前端 HTML 一直会回 200，
后端死了它照样回 200 —— 于是「端口通了」被当成「应用活着」。实现了契约的成员都该这么写。

**app — Hertz**（本机实际在用的一份，2026-11-01 实测）

```toml
name  = "hertz"
title = "Hertz"
type  = "app"
open  = "ai.hertz.app"
icon  = "electron/build/icon.png"

[hertz]
contract = 1
capabilities = ["health", "ai-text"]
```

`app` 类不由 Arborist 构建：成品得 repo 自己产出并装/注册好（这里是 `pnpm --filter hertz-electron build:dir` 到 repo 内，再 `lsregister -f` 注册）。`open` 写 bundle id，运行态走 `lsappinfo`；写应用名则走 `pgrep -x`，打包后的进程名未必等于应用名。

**menubar — Thistelles**（住在清单目录，本机实际在用的一份）

```toml
name  = "thistelles"
title = "Thistelles"
type  = "menubar"
open  = "com.thistelles.app"
icon  = "icon.png"
```

`open` 写 bundle id 而不是应用名，是因为运行态检测分两条路：应用名走 `pgrep -x`（只认进程名），bundle id 走 `lsappinfo`。Thistelles 打包后的进程名是 `PythonRuntime`，写 `"Thistelles"` 的话灯会永远灰着——而“永远灰”看起来像“没在跑”，不像“检测失灵”。不写 `login` 就不碰登录项：登录项管理要一次性 Automation 授权，不该在登记成员那一刻被顺手触发。

**app + 平台增强 — Axiforge**（M2 首份带 `[hertz]` 的真实清单，写在它自己 repo）

```toml
name  = "axiforge"
title = "Axiforge"
type  = "app"
open  = "com.axiforge.desktop"
notes = "叙事 IR / AXS / .axsp；Tauri + SQLite，独立发布"

[hertz]
contract = 1
entry = "/studio/projects"
capabilities = ["health", "deep-link"]
```

Axiforge 侧还有一个可选桥接模块（`apps/web/src/shared/platform/arboristBridge.ts`）用同一份契约自证「我声明的能力我都实现了」。它的形状值得抄：**导入零 I/O、一次调用一次请求、探测失败不影响核心创作**——Hub 没开时应用该干什么干什么，这才是「可选」的意思。

## 清单目录

`~/.arborist/members/<name>/app.toml` 是给「成品装在 `/Applications`、源码仓不在这台机器」的 app 用的。几条边界，都是它的形状决定的：

- 只对 `app` / `menubar` 成立。`web` 类的 `start` 以 repo 根为工作目录，清单目录里没有代码可跑。
- 它是清单，不是仓库的替身：右键“在 Finder 里显示”指向 `app.toml` 本身，`icon` 也相对这个目录。
- 图标不必手工做：`sips -s format png --resampleWidth 128 /Applications/Xxx.app/Contents/Resources/*.icns --out icon.png`。
- 未注册计数只数 roots 里的第一层子目录，所以这个目录里只放「每个都登记好了」的子目录，别往里堆临时东西。
