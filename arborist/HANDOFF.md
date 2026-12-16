# Arborist 交接文档

> **位置变更（2026-11-01）**：源码已迁入 `Hertz/arborist/`，本目录即真相源；原
> `/Users/young/Code/Arborist` 保留为迁移恢复点（基线 `820d79b`），不再并行开发。
> 下文命令里的「都在 `/Users/young/Code/Arborist` 下执行」按**本目录**理解；
> 首次装依赖要加 `--ignore-workspace`（否则 pnpm 会一路向上装到 Hertz 工作区，
> 而 `node_modules` 一直是空的）——理由见 Hertz 的 `docs/HUB.md` §6。
>
> **M2 之后（2026-11-01）**：本仓新增 `sdk/` 子包（`@arborist/sdk`），`app.toml` 的
> `[hertz]` 段从「被忽略的未知段」变成「解析时校验的结构化字段」。契约的权威在
> `sdk/src/contract.ts`，取舍见 Hertz 的 `docs/decisions/D-237-sdk-boundary-and-source-consumption.md`。

写给接手的 agent。你没有任何前情对话上下文，本文档 + 仓库里的既有文档就是全部背景。**按顺序读**：`README.zh-CN.md` → `PROJECT.md`（设计决策记录，必读）→ `PLAN.md`（v1 与 v0.2 的里程碑，含验收标准）→ 本文档。契约规范在 `docs/app-toml.md` 和 `docs/arbor-status.md`。

## 项目是什么

Arborist 是主人（emVisible，本地用户 `young`）的个人 app 中控台：常驻 macOS menu bar 的 Electron 应用，管理他自己开发的一批小软件（web 服务 / 桌面应用 / menu bar 守护三类）。它是《The Grove 个人数字生态蓝图》中 Grove 模块的落地形态——中控台先行，浏览器门户已随 v0.2.0 交付。定位一句话：**管点火，不管聚合；产品模式，不是开发模式**。

当前状态：**v0.2.0 已发布**（dmg 在 `release/Arborist-0.2.0-arm64.dmg`），之后有一批**未发版**改动：清单目录（决策 9）、成员接入、门户文案修复、慢启动修复、`start_timeout_ms`、全局快捷键，以及 **M2 的平台契约落地**（`sdk/` 子包 + `[hertz]` 段校验 + `AppView.hertz`）。门禁一条命令跑 **98 个测试**（`tests/` 58 + `sdk/tests/` 40），全绿；SDK 接受 `ai-text`（M3）与 `actions`（M4）能力；M4 起写动作要配对凭据（对端只存哈希），门户用每启动注入的同源令牌。

真实注册表有 **五个成员**：Arborist 自注册 + **Ametrine**（web；栈在跑时契约回 `ok`，绿）+ **Hertz**（app，v0.42.0，repo 内构建经 LaunchServices 注册）+ **Thistelles** / **MiniStat**（menubar，住清单目录）。**v1 验收的「三类 app 各至少一个真实成员」到此满足**；未注册目录剩 5 个。Ametrine 侧改动已提交（它自己 repo 的 `9d52dee`）；Hertz 与 **Axiforge** 的 `app.toml` 均已入库。

## 架构速览

```
sdk/                @arborist/sdk：平台契约最小包（**零运行时依赖**）
  src/contract.ts    词汇表 / 四态 CapabilityResult / 契约协商
  src/validate.ts    manifest 校验器 + [hertz] 段读取（读与判分离）
  tests/             21 条：依赖守卫 + 契约夹具判据
src/main/core/      纯 Node 核心逻辑（零 Electron import → vitest 可直接集成测试）
  config.ts         ~/.arborist/config.toml 加载（roots / poll_interval_ms / port）
  registry.ts       roots 第一层子目录扫 app.toml，解析校验，统计未注册数；
                    **M2 起在这里校验 [hertz] 段**（坏清单 → 解析错误）
  manager.ts        状态机与轮询中枢（web 全生命周期 + app/menubar 慢轮询 + 事件总线）
  supervisor.ts     进程组 spawn/组杀（TERM→5s→KILL）、pidfile、端口兜底击杀、git 分支检查
  prober.ts         三级就绪探测：/api/arbor/status 契约 → manifest.ready → tcp
  openers.ts        open -a/-b 启动 + pgrep/lsappinfo 运行态检测
  loginitems.ts     System Events osascript 登录项读写（权限被拒抛 AutomationError 降级）
  httpapi.ts        本地 API + 门户宿主（127.0.0.1:8790，X-Arbor 头防跨源 CSRF）
src/main/           Electron 壳：index.ts / tray.ts（含告警图标切换）/ window.ts / ipc.ts
src/preload/        contextBridge 白名单 API（window.arbor）
src/renderer/src/   React dropdown 面板 + LogView + mock.ts（浏览器预览用）
src/shared/types.ts 前后端共享类型（M2 起含 HertzInfo / AppView.hertz）
src/shared/sdk.ts   SDK 的**唯一**入口垫片（相对路径接源码；换包引用只改这一行）
resources/portal/   门户页（无构建单文件 HTML，时间氛围主题）
scripts/            gen-icons.mjs（零依赖 PNG 编码器）/ preview 两件套
fixtures/           spawn-tree.sh / serve.mjs（集成测试夹具）
tests/              8 文件 48 用例
```

数据流：registry 发现 → manager 持状态机 → poll 驱动灯色 → 事件 `update`/`refresh` 广播到托盘面板与门户。状态不持久化（认领 = 重启后重新轮询）。`[hertz]` 段随 `AppView.hertz` 原样下传到消费端（Hertz 的 `/hub` 页显示能力徽标）——**本进程不解释它的语义**，只校验与转发。

## 不可推翻的决策（详见 PROJECT.md 决策记录 1–8）

1. 产品模式：不管环境构建/依赖/迁移；web 服务限定 main 分支启动（`branch` 黄灯拒启）。
2. manifest 约定，不做扫描推断（roots 下找 `app.toml` 文件本身是确定性查找）。
3. menu bar 常驻为主形态；门户是同源消费端，不做第二套部署。
4. 运行时 npm 依赖白名单：**仅 smol-toml**。新增任何依赖都需要充分理由。
5. 状态 = 健康检查轮询结果，不记录"谁启动的"。
6. CLI 类 app 不进注册表（跑完即退，无"启动"语义）。
7. 成员一律平级，无特殊逻辑。
8. 本地 API 的 `X-Arbor` 头防线与"永不批准 CORS 预检"不可拆。
9. **`[hertz]` 段由 `sdk/` 定义，注册表只做校验与转发**（M2）：本进程不实现任何能力语义。
   没有 `[hertz]` 段是合法状态（只登记不增强），坏清单一律在**解析时**变成错误——
   等消费端读的时候才发现，等于让坏数据一直躺在注册表里。
10. **能力白名单分「未知」与「预留」两种拒绝**（M2，M3/M4 起 `ai-text`/`actions` 已接受）：`notify`/`files` 是平台
    还没接受的能力，声明它们要报 `capability_not_accepted` 而不是含糊的「未知」——「还没做」和
    「你写错了」排查方向不同。`ai-text` 表示**提供**共享文本生成能力（契约见 Hertz `docs/CAPABILITIES.md`）；
    `actions` 表示提供受控动作端点（Arborist 自己声明，Hub 的 action allowlist 要求它）。
11. **SDK 零运行时依赖，且不含任何传输实现**（M2）：没有 fetch / fs / child_process。
    `smol-toml` 只作为测试依赖出现在 `sdk/package.json` 的 devDependencies 里。
12. **写动作要配对凭据，不拿 `X-Arbor` 当身份**（M4，Hertz D-240）：
    `~/.arborist/pairings.json` 只存 sha256 哈希（0600）；写动作要求 `X-Pair-Client` /
    `X-Pair-Credential`（缺失/错误/撤销一律 401）；`/api/pair` 仍只靠回环 + `X-Arbor` +
    冲突保护；只读 `/api/apps` 不要求配对；门户用每次启动生成的同源内存令牌。

## 工作纪律（主人明确的协作方式）

- **先计划后动手**：大改动先在 PLAN.md 落盘里程碑（M 编号 + 验收标准），再逐里程碑实现。每个里程碑独立验收、独立提交，commit 风格 `M6: xxx — yyy`（英文简述）。
- **验收三件套全绿才提交**：`pnpm typecheck && pnpm test && pnpm build`。注意：把 `pnpm test` 接管道 `tail` 会吞掉失败退出码，别这么写。
- 文档语言：设计记录/计划/CHANGELOG 用中文，README 中英双份同步改。
- lean 原则：注释/文档/测试都要挣得自己的位置，反对过度产出；backlog 用编号防漂移（见 PLAN.md §9）。
- 主人喜欢在动手前被 grill（对方案提尖锐问题），重大方向先对话再写码。
- 与主人交流用中文。

## 常用命令（都在 `/Users/young/Code/Hertz/arborist` 下执行）

```
pnpm dev            # 开发运行：保留 Dock 图标并在启动时自动打开面板；打包版仍是纯菜单栏（快捷键兜底）
pnpm typecheck && pnpm test && pnpm build   # 验收三件套（pnpm test 含 sdk/tests，合计 98 条）
pnpm preview:ui     # 浏览器调 dropdown UI（mock 数据，不起 Electron）
pnpm preview:portal # 浏览器调门户页（假数据，端口 5178）
pnpm dist           # 打 dmg（必须带镜像环境变量，见下）
node scripts/gen-icons.mjs   # 重新生成托盘/应用图标（改图标后必须跑）
```

SDK 单独跑（装好它自己依赖时）：`cd sdk && pnpm typecheck && pnpm test`。
**本机 `pnpm install` 跑不完**（离线 metadata 缺 react 等 tarball）——2026-11-01 是用
`node_modules` 软链到迁移恢复点的方式跑的三件套，跑完已删；换机器按 §6 正常装。

冒烟（打包后端到端）：启动 `./release/mac-arm64/Arborist.app/Contents/MacOS/Arborist`，等 6 秒，`curl -H "X-Arbor: 1" http://127.0.0.1:8790/api/apps` 应返回 JSON（含 arborist 自身），无头 curl 应 403，`curl http://127.0.0.1:8790/` 应返回门户 HTML，然后 kill 进程。

## 本机环境地雷（前一个 agent 实测踩过，务必照做）

1. **GitHub release 下载被网络拦截**：装依赖/打包必须带 `ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/`。若 `node_modules/electron/dist` 缺失：`ELECTRON_MIRROR=... node node_modules/electron/install.js`。
2. **pnpm 10 默认拦截 postinstall**：package.json 已配 `pnpm.onlyBuiltDependencies`（electron/esbuild）；换机器或重装后注意 electron 二进制是否真的就位。
3. **git push 到 GitHub 间歇性失败**（HTTP2 framing / 连不上）：重试即可，必要时 `git -c http.version=HTTP/1.1 push`。gh api 可用于探连通性。
4. **被 SIGKILL 的拷贝版 Apple 签名二进制会卡在 UE（exiting）状态不被回收，pgrep 永远可见**：测试夹具禁止 cp 二进制，用 symlink 指向 `/bin/sleep`（见 `tests/openers.test.ts` 注释）。进程名夹具须 ≤15 字符（p_comm 截断）且带 pid 保证跨运行唯一。
5. shell 工具的 cwd 可能被重置回 `/Users/young/Code`，命令里显式 `cd /Users/young/Code/Hertz/arborist`。
6. **Vite 在 macOS 把 `localhost` 解析成 IPv6，只监听 `[::1]`**：manifest 写 `http://127.0.0.1:8000` 就必须让前端显式绑 IPv4（`pnpm dev --host=127.0.0.1`；写成 `pnpm dev -- --host=...` 时 pnpm 会把 `--` 原样交给 vite，参数等于没传）。症状是「浏览器打开 localhost:8000 一切正常，中控台灯永远不绿」，2026-10-26 实测踩过。
7. **Ametrine 冷启动 75–120s**（torch 导入），而缺省启动 watchdog 是 60s（`manager.ts` 的 `opts.startTimeoutMs ?? 60_000`）。已按成员修掉：`app.toml` 的 `start_timeout_ms = 180000` 覆盖缺省，慢启动不再闪「启动超时」；自愈后自动开浏览器的那一半也修了（两条都有用例）。成员的预算自己声明，别抬全局缺省。
8. **pnpm 虚拟 store 的悬空链接会让 electron-builder 直接失败**（Hertz 实测）：`node_modules/.pnpm/node_modules/@gsap/react` 与 `gsap` 是锁文件里已不存在的旧链，electron-builder 遍历时 ENOENT。确认 `grep -c '@gsap/react' pnpm-lock.yaml` 为 0、且 `find node_modules/.pnpm/node_modules -maxdepth 2 -type l ! -exec test -e {} \; -print` 只报这两条，`rm` 掉即可，不需要 `pnpm install`。
9. **Ametrine 数据层是三套东西拼的**：原生 Postgres（`.env` 指向 `young@localhost:5432`，用 `brew services start postgresql@18` 起；compose 里的 postgres 会和它撞 5432，**别跑整份 `docker compose up`**）+ compose 的 redis（`docker compose -f apps/database/docker-compose.yml up -d redis`）+ 一个 10/18 建的 embedded Milvus 裸容器（`ametrine-milvus`，ETCD_USE_EMBED + 本地存储，无 compose 标签、不需要 MinIO）。MinIO 镜像在本机镜像源上拉不下来（两个 tag 都 EOF），所以 compose 的 milvus 起不了。Docker Desktop 若不开机自启，Redis/Milvus 重启后缺席，契约会如实回 degraded。
10. **菜单栏满时状态项会被挤到刘海下，系统不报错**（2026-11-01 实测）：`Tray.getBounds()` 量到 `{x:713,y:0,w:32,h:37}`（屏宽 1470，正中是刘海），图标完全不可见；临时退掉 Thistelles 让出一格，树图标立刻出现在最左侧。兜底入口是全局快捷键 `⌥⌘A`（config 的 `hotkey`，改完重启生效）。排查这类"应用没反应"还要看单实例锁：旧实例没退干净时再跑 `pnpm dev` 会静默退出、终端什么都不报。
11. **在本目录跑 `pnpm install` 会装到 Hertz 工作区**（2026-11-01 踩过）：Hertz 根有 `pnpm-workspace.yaml`，pnpm 一路向上找到它，把这次安装当成「装 Hertz 工作区」，于是 `arborist/node_modules` **一直是空的**，报错形状是「vitest/tsc 找不到」。必须 `--ignore-workspace`；再叠 `ELECTRON_SKIP_BINARY_DOWNLOAD=1` 省掉 100MB+ 的 Electron 二进制（三件套用不到它）。
12. **WorkBuddy 沙箱会拦两种构建动作，症状像代码错但跟代码无关**（2026-11-01 实测）：它的 FS broker 不认 `mkdir(exist_ok=True)`，残留的 `pytest-of-unknown` 会让 Hertz 全量 pytest 报 169 个 fixture error（`FileExistsError`）；它的 safe-delete 守卫会拦 `vite build` 清空 `dist`（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`）。删掉残留目录或关沙箱重跑即可，**别为此改代码**。

## 主人的生态背景（接活时对齐用）

- 活跃 app：Ametrine（web，FastAPI，repo 有 dev.sh，正在重构）、Hertz（Electron 桌面平台，最活跃）、Axiforge（**Tauri** + React + Rust，`~/Code/Axiforge`，pnpm monorepo：apps/{web,desktop,admin,nexus} + packages/{core,axs,editor-core,ui}）、Ginko（存疑）；menu bar 类：Thistelles、ministat、sidereal-desk。
- `~/Code` 是源码根（当前 5 个未注册目录：Axiforge、Axis、VisualNovel、_refs、rewind）；游戏项目在 `~/Game`。
- 蓝图（Ginkgo 成就/Pota AI 中台/Canopy 社区/Nexus 笔记/Zap 工具包）大部分未建或放弃，Arborist 只关心"活着的成员"。

## 成员接入（2026-10-26 / 11-01 实测）

**Ametrine 已注册为 web 成员**，改动落在它自己的 repo，**全部未提交**（Ametrine 有主人自己的未提交改动；版本号与 CHANGELOG 的升档是他的事）。五个文件：

- `app.toml`（新增）—— 见 `docs/app-toml.md` 的实例，那份就是这台机器上真的在跑的
- `arborist-start.sh`（新增，+x）—— 产品入口：前台拉起后端 :3000 与前端 :8000，任一头掉了就整体退出；不装依赖、不跑迁移、不起 Docker（决策 1）。与 `dev.sh`（给人用的 tmux 开发编排）刻意分工
- `apps/backend/src/system/arbor.py`（新增）—— `GET /api/arbor/status` 契约。两处形状要求破了不会报错、只会静默失效，都写在文件头注释里：默认响应类 `IResponse` 会把 dict 包进 `{code,message,data}` 信封（所以必须显式 `JSONResponse`）；`Depends(get_redis)` 在 Redis 死时自己抛异常变成 500 信封（所以三项检查在函数体内自己做）
- `apps/backend/main.py`、`apps/backend/src/middleware/tags.py` —— 各一行接线

实测证据（不是我推断的）：以 supervisor 同样的方式（detached 独立进程组 + 日志落盘）跑 `arborist-start.sh` → 3000/8000 起来 → `probeApp()` 返回 `source: 'contract'`、`state: 'degraded'`、line 点名 `redis/milvus` → 组杀后 IPv4 端口无监听、无残留进程。验证用的是临时探针测试，跑完已删，不在树里；重跑办法：把 `discoverApps(['~/Code'])` 与 `probeApp()` 在栈起来时调一次。

**Thistelles / MiniStat 走清单目录接入**（PROJECT.md 决策 9）：`~/.arborist/config.toml` 的 roots 加了 `~/.arborist/members`，两个成员各一份 `app.toml` + 从 `.app` 包 sips 出来的 128px `icon.png`。零代码改动——发现机制本来就只认「root 的第一层子目录里有 app.toml」。同样用真代码路径验过：`loadConfig()` → `discoverApps()` 得到 4 个成员、0 解析错误、未注册 6；`appRunning()` 正反对照：Thistelles（当时在跑）= true、MiniStat（没跑）= false。**托盘里点一次「重扫」即可看到 5 个成员**（`rescan()` 会重新读 config，不需要重启）。

**Hertz（app 类）2026-11-01 接入**：清掉 pnpm 虚拟 store 里两条旧悬空链（环境地雷 8）后 `pnpm --filter hertz-electron build:dir` 出 v0.37.0（1.2GB，含 Python 后端）；`lsregister -f electron/release/mac-arm64/Hertz.app` 让 `ai.hertz.app` 解析到 repo 内构建（旧的 `/private/tmp` 记录被新注册压过）；manifest 用 bundle id 而不是应用名。实测：`open -b ai.hertz.app` rc=0、lsappinfo 在跑与退出两向都对；真 roots 扫描 5 成员 / 0 错误 / 未注册 5。**manifest 未提交**——Hertz 的 AGENTS.md 要求提交前跑 `--quick`，留给主人。

**其余活跃成员别按「放个 app.toml 就行」估工**（交接文档上一版就是这么写的）：

| 成员 | 这台机器上的现实 | 还缺 |
|---|---|---|
| Hertz | 已接入（2026-11-01）：`pnpm --filter hertz-electron build:dir` 出 v0.37.0 → `lsregister -f` 注册 repo 内包 → manifest 用 `ai.hertz.app` | 实测 `open -b` rc=0、在跑/退出两向都验过；但成品是 repo 内 1.2GB 构建（没装 /Applications），删 `electron/release/` 成员就失效 |
| Axiforge | Tauri 桌面从未构建（全仓 0 个 `.app`），只有 `pnpm dev:desktop`；**M2 已写好 `app.toml`**（`com.axiforge.desktop` + `[hertz] contract=1 entry=/studio/projects capabilities=["health","deep-link"]`），已入库 | 构建产物；`app.toml` 要主人提交进它自己 repo 才真的成为成员 |
| Thistelles | 源码仓不在本机（uv receipt 指向已删除的 `~/Code/Thistelles`），只有 `/Applications` 里的成品在跑 → **已接入清单目录** | 已接入；`open` 必须写 `com.thistelles.app`，因为打包后的进程名是 `PythonRuntime`，`pgrep -x Thistelles` 匹配不到 |
| MiniStat | 同上 | 已接入（`com.ministat.app`）；没声明 `login`，登录项状态仍归主人自己管 |
| Ametrine 想真绿 | **已绿**：原生 PG（`brew services start postgresql@18`）+ compose redis 容器 + 10/18 就存在的 embedded milvus 容器；契约实测 `{"state":"ok","line":"v0.3.0 · 依赖全部正常"}` | 常驻前提：Docker Desktop 得开机自启（未验证）；Milvus 那只是 `docker run` 建的裸容器，不归 compose 管 |

**M2 的平台契约接入（2026-11-01）**：`sdk/` 子包落地后，`app.toml` 的 `[hertz]` 段变成
**解析时校验**的结构化字段——声明平台没接受的能力会让该成员直接进 `errors[]`
（错误串带 `app=` 与 `capability=`），解析通过的段随 `AppView.hertz` 下传给 Hertz 的
`/hub` 页显示能力徽标。Axiforge 侧另有一个可选桥接模块
（`apps/web/src/shared/platform/arboristBridge.ts`，10 条判据：导入零 I/O、单次尝试、
探测失败不影响核心创作），**不在本仓**，按规矩不由这边代提交。

## 下一步（按建议优先级）

**待主人定档（上面表格里「还缺」那列都是决定，不是工时）**：Axiforge 是否构建成品（它的 `app.toml` 已入库）；数据层常驻（Docker Desktop 开机自启、Milvus 裸容器的归属）；Hertz 是否装进 `/Applications`（现在是 repo 内构建 + LaunchServices 注册）。

**v0.3 候选（动手前先和主人对齐）**：
1. `/api/arbor/search` 全局搜索 + 门户搜索框——前置条件：≥3 个成员实现 status 契约。
2. 端口冲突仲裁（当前行为：探测超时→红灯，日志可解释）。
3. 自动更新（个人用，可先做"检查 GitHub release 提示"轻量版）。
4. Playwright E2E。
5. v1 遗留手工回归项：Hertz 一键打开、Thistelles 登录项开关真实验证（需要主人在场授权 System Events）。

**平台侧（跟着 Hertz 的 M 编号走，别单独排期）**：M3 是第一个共享能力（可选 AI 文本生成），
前置条件是把 Hertz AI 层对 Pipeline/Monoline 的反向依赖摘掉；写操作授权（配对/审计）属 M4。
**别在这边提前开口子**——`HUB_ACTIONS` 现在只有 `open`，放开任何一个写动作都必须连着
配对与审计一起交付。

**修 bug 时的锚点**：状态机转移全在 `manager.ts` 的 `applyProbe`/`poll`；停止语义在 `supervisor.ts`；灯色映射 CSS 在 `app.css` 与 `resources/portal/index.html` 两处（改动要同步）。
