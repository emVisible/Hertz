# Hertz 平台化重构方案

- 日期：2026-11-01
- 状态：实施中 —— M0 + M1 + M2 已交付（0.38.0 / 0.39.0；D-236、D-237）；M3 前置（AI 适配器
  与内容业务解耦 + Hertz 自报健康）已交付（0.40.0，D-238）；M3 的**提供方与契约**已交付
  （0.41.0：`ai-text` v1，D-239），**消费方（Axiforge）支线因 ADR-031 不再适用、未验收**；
  M4 已交付（0.42.0：配对凭据 + `(arborist, actions, open)` allowlist + 审计 + 撤销 + CSRF，D-240）；
  M5–M6 未开始
- 范围：Hertz、Arborist、Axiforge；Ametrine 仅作为后续 Web 契约验证成员
- 本文权威于：平台化目标架构、项目职责边界、迁移顺序与阶段验收

> **For agentic workers:** 本文是总体设计规格，不是可直接批量执行的任务清单。每个阶段开始前，必须用 `superpowers:writing-plans` 为该阶段单独生成实施计划，再用 `superpowers:subagent-driven-development` 或 `superpowers:executing-plans` 执行。

**Goal:** 将分散的个人项目演进为「统一 Arborist SDK + Hertz Hub + 独立应用」生态，同时保留各应用独立运行、独立发布和独立拥有业务数据的能力。

**Architecture:** Arborist SDK 提供版本化契约与可选共享能力；Hertz Hub 提供统一注册、管理入口和联动增强；Arborist Lifecycle 继续作为独立系统 companion；业务应用通过公开契约接入，不依赖 Hertz 内部实现，也不把数据库、进程或领域模型并入 Hub。

**Tech Stack:** Hertz 现有 Electron / React / TypeScript / FastAPI / PostgreSQL，Axiforge 现有 Tauri / React / TypeScript / Rust / SQLite，Arborist 现有 Electron / TypeScript / 本地 HTTP API；SDK 首先服务 TypeScript 消费方，Python 与 Rust 通过语言无关的 manifest 和本地 HTTP 契约接入。

**Spec:** 本文即总体规格；后续阶段实施计划必须引用本文件路径。

## Global Constraints

- Hertz Hub 关闭后，其他业务应用必须仍能启动并使用其本地核心功能。
- 应用独立进程、独立发布；不得为了「统一」把 Axiforge 从 Tauri 改写为 Electron。
- 各应用继续独占自己的数据库、迁移、文件格式与领域模型；禁止共享业务数据库和跨库查询。
- SDK 与 Hub 不得 import 任何业务领域模块；共享能力只能通过公开契约消费。
- Arborist 的 `/api/arbor/status` 三字段契约保持只加不改；现有 `app.toml` 必须继续可解析。
- 第一期不建立中央事件总线、统一账号、统一业务存储、动态远程插件加载或跨应用全局搜索。
- 所有跨进程写操作必须显式授权；仅监听 `127.0.0.1` 不等于完成鉴权。
- 每个阶段都必须交付一个可独立验收的垂直切片，不以「底层框架已完成」作为完成定义。
- 不覆盖各项目当前未提交文件；实施时使用独立分支，提交与推送仍按各仓库授权纪律执行。

---

## 1. 方向判断

### 1.1 从「启动器生态」改为「应用平台生态」

Arborist 原始目标是统一个人项目的日常入口。它已经解决启动、停止、健康和日志，但如果继续以它为中心增加业务聚合，就会要求每个成员不断为 Arborist 做专门集成，最终形成一个依赖所有项目、却不拥有任何共享开发能力的薄弱中心。

新方向把中心移到 Hertz：

- **开发时统一**：应用由同一套 SDK、契约和工具派生。
- **使用时统一**：Hertz Hub 提供应用入口、状态、管理和可选联动。
- **运行时解耦**：应用仍是独立产品，不是 Hertz 页面里的 iframe，也不是宿主进程中的代码包。
- **数据仍解耦**：平台统一能力，不统一业务所有权。

这不是把现有 Hertz 业务扩大成巨型单体，而是把现有 Hertz 拆成两个逻辑角色：

1. **Hertz 内容应用**：现有采集、制作、审核、发布、Studio、Monoline、MD Studio 等业务。
2. **Hertz 平台**：新抽出的 SDK、Hub 和系统 companion。

「Hertz」以后可以指整个生态；提到具体代码时必须区分「内容应用」「Hub」「SDK」，不能只写「Hertz 侧处理」。

### 1.2 推荐职责表

| 组成 | 负责 | 明确不负责 |
|---|---|---|
| Arborist SDK | 应用身份、manifest 类型、能力接口、版本协商、可选客户端适配器 | 业务页面、业务数据库、强制 UI 框架、Hub 进程 |
| Hertz Hub | 应用列表、注册发现、启动入口、状态展示、授权、深链、后续跨应用动作 | 接管应用数据库、托管所有业务后端、成为应用运行前提 |
| Arborist Lifecycle | 进程生命周期、运行态探测、日志、login item、系统级故障救援 | 内容业务、应用领域状态、跨应用数据聚合 |
| Hertz 内容应用 | 现有内容生产全链路及自身后端、内嵌 PostgreSQL | 平台级应用注册真相源、其他应用的数据与进程 |
| Axiforge | 叙事 IR、AXS、编辑器、Player、`.axsp`、SQLite 与本地素材 | Hertz 内容流水线、平台通用进程管理 |
| Ametrine | 自有知识库业务与数据层 | 为证明平台存在而提前迁移 |

### 1.3 已否决的三种形态

1. **所有功能塞进同一个 Hertz 进程**：开发初期看似方便，但故障、发布和依赖都会连坐，已否决。
2. **Arborist 继续扩张为业务中台**：每个集成都成为定制开发，且无法统一应用开发体验，已否决。
3. **先做一个通用插件框架，再寻找使用方**：容易得到庞大但错误的抽象；必须先由 Hertz 内容应用与 Axiforge 两个真实消费者验证，已否决。

---

## 2. 现状事实与重构约束

### 2.1 Hertz

Hertz 0.37.0 当前是本地优先的单用户内容应用，不是平台宿主：

- pnpm workspace 目前只有 `frontend`、`electron`、`packages/*`，公共源码包只有 `@hertz/mdcore`。
- `backend/factory/registry.py` 静态装配内容业务、调度器、事件、AI 与存储，不是应用注册表。
- 前端导航、后端路由、Pipeline step 和采集源均为静态注册，不存在动态应用扩展模型。
- `backend/infrastructure/events.py` 是进程内事件广播并通过 SSE 暴露，不是可靠跨进程消息总线。
- `electron/src/main.ts` 在打包态启动自己的后端与内嵌 PostgreSQL，并在退出时终止它们。这个行为可以继续属于「Hertz 内容应用退出」，但绝不能扩散为 Hub 退出时终止其他应用。
- AI 层已有 Provider Protocol、角色路由和密钥管理，但通用层与 Pipeline、Monoline 存在反向业务依赖，不能原样抽包。
- `@hertz/mdcore` 是排版领域内核，不应因为已经独立成包就被认定为整个平台的基础 SDK。

因此，Hertz 的第一步不是「把现有模块挪到 packages/sdk」，而是划出平台与内容业务之间的依赖禁令。

### 2.2 Arborist

Arborist 0.2.0 已具备平台需要的系统层能力：

- `app.toml` 显式注册、三类应用、生命周期管理、进程组停止、日志、运行态探测。
- `/api/arbor/status` 可选健康契约及降级探测。
- 本地 HTTP API、门户、CSRF 防线和全局快捷键。
- 状态轮询认领使 Arborist 自身重启不需要迁移运行状态。

这些能力应直接复用。Arborist 的「收敛」是**职责与源码归属收敛**，不是取消独立进程：SDK 与 Lifecycle 源码统一迁入 `Hertz/arborist/`，Lifecycle 仍作为独立 companion 运行。

### 2.3 Axiforge

Axiforge 是适合验证 SDK 的第二个真实消费者，因为它同时具有独立产品语义和清晰的适配器边界：

- Tauri + React + Rust + SQLite 与 Hertz 技术栈不同，可以验证 SDK 没有 Electron 绑定。
- `StorageProvider`、`AssetStore` 和 `draftDeps` 已提供依赖注入口。
- 本地规则引擎可以在没有模型和 Hub 时完成核心创作，符合「Hub 可用则增强，否则独立」。
- `.axsp`、AXS、StoryCompiler、Draft/Transaction 和本地素材路径均是 Axiforge 自有领域，不应迁移。
- `.axsp` 内部的 `manifest.json` 是作品容器清单，不能与平台应用 `app.toml` 混为一谈。
- 创作者和玩家身份已有本地语义，平台化第一阶段不接统一身份，避免隐式改变数据归属。

---

## 3. 目标架构

### 3.1 逻辑视图

```text
                         Hertz Hub
        应用入口 / 状态 / 授权 / 深链 / 可选联动
                           |
                只依赖公开应用契约与 SDK 类型
                           |
        +------------------+-------------------+
        |                                      |
 Arborist companion                       可选能力适配器
 启动 / 停止 / 探测 / 日志                 AI / 通知 / 文件等，逐项增加
        |                                      |
        +------------------+-------------------+
                           |
             独立应用，各自进程与各自发布
        +----------------+----------------+----------------+
        |                |                |                |
 Hertz 内容应用       Axiforge          Ametrine         后续应用
 自有后端与 PG        自有 SQLite       自有数据层        自有领域
        |                |                |                |
 可脱离 Hub 使用     可脱离 Hub 使用    可脱离 Hub 使用   可脱离 Hub 使用
```

关键规则：

- Hub 是**增强型控制面**，不是应用运行时。
- SDK 是**契约与适配器集合**，不是业务代码总仓库。
- Arborist 是**系统 companion**，不是 Hub 的业务数据库。
- 应用间不直接读取彼此数据库；后续协作只通过显式动作或文档引用。

### 3.2 进程与故障边界

第一阶段采用以下进程归属：

1. Hertz 内容应用继续管理自己的 FastAPI 后端和内嵌 PostgreSQL。
2. Arborist 继续独立常驻，管理被它启动的外部应用进程。
3. Hertz Hub 先作为现有 Hertz Electron/React 内的逻辑模块出现，通过 Arborist API 获取系统状态。
4. 退出 Hertz Hub 可以关闭 Hertz 内容应用自己的后端，但不得停止 Arborist、Axiforge 或其他独立应用。
5. 如果以后将 Hub 拆成独立应用，必须先证明它与内容应用的配置、窗口和生命周期已经解耦；拆分不是第一阶段前提。

### 3.3 为什么不让 Arborist 变成 Hertz 内嵌模块

- Hertz 内容应用崩溃时，外部仍有独立工具查看日志和停止失控进程。
- Arborist 可以管理 Hertz 自身，避免「宿主必须由自己救援」的循环依赖。
- 现有进程组、状态认领、门户与安全测试不必重写。
- Axiforge 等应用不必因为使用 SDK 而附带 Electron 运行时。

Lifecycle 产品名保持为「Arborist Lifecycle」，但独立进程边界应保留。

### 3.4 源码与版本归属

Arborist SDK 与 Arborist Lifecycle 的源码统一放在 `Hertz/arborist/`。本次迁移以原 Arborist 仓库提交 `820d79bf1e1f324c469652dc5915ed99f7db313b` 为基线；后续版本更新只在 Hertz 工作区进行，原 `/Users/young/Code/Arborist` 保留为迁移恢复点，不作为并行开发真相源。

源码迁移不等于构建接线已经完成。`arborist/` 是否加入根 pnpm workspace、如何复用依赖与门禁、如何独立打包 Lifecycle，由 M0 + M1 实施计划明确；在完成这些验收前，不把「目录已复制」宣称为「SDK 已交付」。

---

## 4. 契约设计

### 4.1 三层契约，不做一个大包

| 层 | 内容 | 稳定性要求 |
|---|---|---|
| 应用描述契约 | `app.toml`、应用 ID、类型、入口、版本、能力声明 | 所有应用必须满足；旧文件继续有效 |
| 系统状态契约 | 现有 `/api/arbor/status`、运行态、日志与生命周期动作 | 复用 Arborist；三字段保持冻结 |
| 可选能力契约 | 动作、通知、AI、文件等按 capability 独立版本化 | 应用只实现自己需要的部分 |

不能因为某应用没有 AI、事件或 HTTP 服务，就把它判为「不符合平台」。最低接入只需要 manifest 和独立入口。

### 4.2 `app.toml` 扩展原则

沿用 Arborist 现有文件，不增加第二份应用清单。扩展示意：

```toml
name = "axiforge"
title = "Axiforge"
type = "app"
open = "com.axiforge.desktop"

[hertz]
contract = 1
entry = "/studio/projects"
capabilities = ["health", "deep-link"]
```

约束：

- `name` 继续作为机器 ID，禁止随显示名变化。
- `[hertz].contract` 是整数契约版本，不使用 npm 包版本代替。
- `capabilities` 只声明已实现且通过一致性测试的能力；声明不存在的能力必须使接入检查失败。
- 未出现 `[hertz]` 的旧 manifest 仍可由 Arborist 管理，只是不获得 Hub 增强能力。
- `open`、端口、bundle id 等具体值必须来自各应用真实构建配置，不能由平台猜测。
- 业务配置、数据库路径、密钥和提示词不得进入公共 manifest。

### 4.3 SDK 的最小边界

首个 TypeScript 包只包含：

- 应用 ID、能力 ID、健康状态、深链和版本协商的共享类型。
- 可选能力客户端的接口与显式错误结果。
- 契约测试所需的最小 fixture 与校验器。
- 不包含 React、Electron、Tauri、FastAPI、数据库 ORM 或 Hertz 业务 import。

建议的能力结果形状：

```ts
type CapabilityResult<T> =
  | { status: "ok"; value: T }
  | { status: "unavailable"; reason: string }
  | { status: "degraded"; value: T; reason: string }
  | { status: "error"; reason: string };
```

`unavailable` 不得被当成空结果或成功；调用方必须能区分「Hub 未运行」「能力未声明」「版本不兼容」和「执行失败」。

### 4.4 可选能力接入方式

| 应用形态 | 最低接入 | 后续增强 |
|---|---|---|
| Web | manifest + URL + 现有状态端点 | 本地 HTTP 动作、SSE、AI 适配 |
| Electron 桌面 | manifest + bundle id + 深链 | 主进程适配器或本地 HTTP 能力端点 |
| Tauri 桌面 | manifest + bundle id + 深链 | Rust/TS 适配器；不要求 Electron |
| menu bar | manifest + 运行态 + login item | 仅在有真实动作需求时增加 |

没有本地 HTTP 服务的桌面应用不应为了平台化被迫常驻一个端口。

### 4.5 版本与兼容

- manifest 契约从整数 `1` 开始；新增可选字段不升主版本，改变既有字段含义必须升版。
- `/api/arbor/status` 继续按原约定只加不改，不用新平台契约替换它。
- SDK 在两个真实消费者验证前保持 `0.x`；这不允许静默破坏契约，破坏性变化仍需新版本和迁移说明。
- 每个 capability 单独声明版本，避免一个 AI 改动迫使所有文件能力消费者升级。
- 一致性测试至少覆盖 Hertz 内容应用、Axiforge 和 Arborist 三类消费者；其中 Arborist 负责旧 manifest 回归。

---

## 5. 数据、身份与安全边界

### 5.1 数据所有权

| 数据 | 唯一所有者 | Hub 可以保存什么 |
|---|---|---|
| Hertz 内容条目、发布、制作、频道 | Hertz 内容应用 | 应用 ID、入口、健康摘要 |
| Axiforge 工程、角色、场景、存档、`.axsp` | Axiforge | 应用 ID、入口、健康摘要 |
| Ametrine 文档、索引、会话 | Ametrine | 应用 ID、入口、健康摘要 |
| 进程 PID、日志、系统运行态 | Arborist | 通过 API 读取，不复制成业务真相源 |
| Hub 布局、配对记录、用户授权 | Hub | 自身配置与授权元数据 |

禁止出现中央 PostgreSQL 中的 `axiforge_projects`、`ametrine_documents` 等业务表。跨应用引用使用「来源应用 ID + 外部对象 ID + 可选快照」，快照不得反向成为真相源。

### 5.2 身份

第一阶段不建立统一账号，也不替换 Axiforge 的 creator/player ID。若后续确需跨应用身份映射，应新增「平台身份 ↔ 应用本地身份」映射表，并先提供迁移、解绑和冲突处理；不得直接把本地 ID 改成 Hub ID。

### 5.3 本地安全

现有 Arborist `X-Arbor: 1` 能挡跨源简单请求，但不是用户级鉴权。平台写操作需要以下边界：

1. 所有服务只绑定 `127.0.0.1`，默认拒绝远程来源。
2. Hub 与应用在首次配对时生成随机凭据，不以固定请求头充当身份。
3. 凭据存入各应用用户配置目录，文件权限为仅当前用户可读写，不进入 repo、日志或 manifest。
4. 动作端点按应用 ID、capability 和动作 ID 做 allowlist；未声明即拒绝。
5. 浏览器调用继续执行 Origin/自定义头与 CORS 防线；不能为了方便开发放开 `Access-Control-Allow-Origin: *`。
6. 健康读取与写操作分级；第一阶段可以只有只读状态和 Arborist 既有受控动作，不提前开放通用 RPC。
7. 错误信息不得回传密钥、数据库 URL 或完整敏感路径。

---

## 6. 三个项目的重构路线

### 6.1 Hertz：先分平台与内容，再抽共享能力

**保留在内容应用：**

- Pipeline、采集、评分、制作、审核、发布、频道和运营成本。
- Studio、Monoline、MD Studio 的宿主业务流程。
- 内容数据库、Alembic migration、内嵌 PostgreSQL 与内容调度器。
- 内容专用提示词、评分规则、人设与洞察。

**逐步进入平台：**

- 应用注册与状态消费的 Hub 模块。
- 与业务无关的 manifest/SDK 类型和契约测试。
- 桌面通知、文件选择等 facade；只有在第二个消费者出现后才抽象。
- AI 的通用 Provider Protocol、连接、密钥和角色路由；必须先移除对 Pipeline/Monoline 的业务反向依赖。

**不进入基础 SDK：**

- `@hertz/mdcore` 整体。它应作为可选领域包被应用复用，而不是所有应用必须依赖的底座。
- 内容 UI 页面、业务 Zustand store、Pipeline SSE 事件格式。
- 仅 Hertz 使用的重型媒体、PostgreSQL 和 Python 运行时依赖。

### 6.2 Arborist：复用系统层，形成 Arborist Lifecycle

第一阶段只增加 Hub 所需的最小只读适配，不重写 supervisor。现有职责继续有效：

- Hertz 内容应用作为 `type = "app"` 成员，仍由自己的 Electron 壳管理内嵌后端。
- Axiforge 作为独立桌面成员，由 Arborist 检测运行态和打开入口。
- Web 成员继续使用现有启动、状态契约和日志能力。
- Hub 不复制 PID、日志和进程状态数据库，只通过 API 读取。

仓库归属已经确定为 `Hertz/arborist/`，后续包名与产品名调整仍应以真实接入需求为依据。代码搬家本身不算阶段成果，也不改变 Lifecycle 的独立进程与独立发布要求。

### 6.3 Axiforge：作为第二消费者验证 SDK，而不是被 Hertz 吞并

迁移顺序固定为：

1. 固化独立运行基线：没有 Hub、没有模型、没有 Hertz 后端时仍可创建、编辑、预览和导出工程。
2. 增加应用 manifest 与 Hub 深链，不改叙事内核。
3. 增加可选 SDK bridge；bridge 不存在时沿用现有本地实现。
4. 通过 `draftDeps` 接入第一个共享 AI 文本能力；失败时保留现有规则降级及 `degradedFrom` 可见提示。
5. 只有真实工作流需要时才接通知、文件或动作，不迁 `StorageProvider` 到中央数据库。

Axiforge 的 Rust/Tauri 壳、SQLite 事务、`.axsp` 和本地素材目录始终保留。

---

## 7. 分阶段实施与验收

每个阶段都有独立回退点。后续阶段不得以前一阶段「代码已写」为开始条件，必须以验收证据为条件。

### M0：决策冻结与独立运行基线

**交付**

- 评审并采纳本规格，将关键取舍写成 Hertz ADR。
- 为 Hertz、Arborist、Axiforge 建立独立运行与现有门禁基线。
- 记录各项目现有未提交文件，实施分支不得混入这些文件。
- 为 Hub 关闭后的应用存活、数据归属和旧 manifest 兼容写出测试设计。

**验收**

- Hertz `bash scripts/verify.sh --quick` 通过；发版相关改动另跑全量及 `scripts/release-check.sh`。
- Arborist `pnpm typecheck && pnpm test && pnpm build` 通过。
- Axiforge 使用其现有 `pnpm check:desktop` 与相关桌面 E2E 门禁通过。
- 三个门禁串行运行，避免 Hertz 全量测试、Axiforge E2E 与桌面栈并发造成资源假故障。
- 用户确认平台、内容应用和 companion 的术语及边界。

**回退**：只涉及文档与测试基线，无产品迁移。

### M1：Hertz Hub 接入 Arborist，先证明控制面复用

**交付**

- 在 Hertz 中增加逻辑独立的 Hub 模块，显示 Arborist 已注册应用、状态与入口。
- Hub 服务端到端调用现有 Arborist API，不新建第二套进程 supervisor。
- Hertz 内容应用自身作为第一个成员出现；Axiforge 可作为只读或打开入口成员，但不要求 SDK 已接入。
- Hub 模块不得 import Pipeline、Monoline、采集或发布代码。

**验收**

- Hub 列表与 Arborist `/api/apps` 同源，状态不另存真相。
- 从 Hub 打开一个独立应用成功；退出 Hertz Hub 后该应用与 Arborist 继续运行。
- Arborist 不可达时，Hub 显示明确 `unavailable`，Hertz 内容应用既有功能不受影响。
- 旧 manifest 数量、解析错误和未注册计数在 Arborist 侧无回归。
- 不做全局搜索、动作编排或新事件总线。

**回退**：移除 Hub UI 与适配器，Arborist 和 Hertz 内容应用仍可独立使用。

### M2：最小 SDK + Axiforge 可选桥

**交付**

- 建立只含平台类型、版本协商和契约校验的最小 SDK。
- 扩展 manifest 但保持 Arborist 旧文件兼容。
- Axiforge 通过可选 bridge 声明应用身份、入口和能力；未检测到 Hub 时不发起无限重试，也不阻断启动。
- 建立 Hertz、Axiforge、Arborist 三方共享的契约 fixture。

**验收**

- SDK 包的依赖检查证明其不依赖 React、Electron、Tauri、FastAPI 或内容业务包。
- Axiforge 在 Hub 运行与未运行两种状态下，核心创作与 `.axsp` 导入导出结果一致。
- 旧 Arborist manifest 不增加 `[hertz]` 也能继续工作。
- 声明不存在能力的 fixture 会被校验器拒绝，错误能指出应用 ID 与 capability ID。
- SDK 不引入共享数据库、统一身份或强制 HTTP 服务。

**回退**：断开可选 bridge，Axiforge 回到原有本地路径，无数据迁移。

### M3：第一个共享能力——可选 AI 文本生成

选择 AI 而不是 UI 组件作为首个共享业务能力，因为 Axiforge 已有明确注入口和独立降级路径，可以验证「共享增强但不形成运行依赖」。

> **实施记录（2026-12-16）**：Axiforge 已于 2026-11-25 采纳 ADR-031「工作台不接 AI」，
> 删除 `draftDeps` / `draftDispatch` / `localLlm` 与后端 LLM 路由；本阶段面向 Axiforge 的
> 交付与验收项不再适用。实际交付为 Hertz 侧 `ai-text` v1 提供方 + 四态契约 + SDK 解析器
> 与五类故障判据（0.41.0，D-239），**不宣称 M3 全量通过**，消费方链路待真实消费者验证。
> 以下原文保留作历史依据。

**交付**

- 从 Hertz AI 层抽出与内容业务无关的文本生成契约和适配器。
- 内容专用提示词、评分、标题、人设和成本归因留在 Hertz 内容应用。
- Axiforge 通过 `draftDeps` 选择 Hertz AI 能力；未配置、Hub 不可用或调用失败时沿用本地模型/规则路径。
- 调用结果显示实际来源与降级原因，不静默把规则结果冒充模型结果。

**验收**

- Hertz 通用 AI 适配器不再 import Pipeline 或 Monoline。
- Axiforge 在 Hertz AI 可用时能走共享能力；关闭 Hertz 后同一工程仍可使用原有本地路径。
- 故障注入分别覆盖未配置、超时、凭据错误、契约不兼容和业务执行失败，五类结果不混为一个布尔值。
- 密钥不出现在 SDK 日志、Axiforge 工程文件或 Hub manifest 中。
- 两端的提示词与叙事解析仍归 Axiforge，Hertz 不接管 AXS 语义。

**回退**：Axiforge 切回原有 `draftDeps.model`；Hertz 内容业务继续走原有 TaskRouter。

### M4：Hub 写操作与授权

> **实施记录（2026-12-16）**：M4 垂直切片只授权已证明的 `open` 动作：allowlist 三元组
> `(arborist, actions, open)`，由 Arborist 的既有受控动作端点执行（spec §5.3.6 允许）；
> 配对凭据、撤销、审计摘要与写端点 CSRF 已落地（0.42.0，D-240）。没有给目标应用新增
> 动作端点契约或新动作（`start`/`stop` 仍未进 Hub allowlist）；配对初始化无交互确认 UI。

**交付**

- 仅把已证明需要的动作纳入 Hub，例如打开指定工程或触发显式应用动作。
- 建立配对凭据、capability allowlist、审计摘要和撤销机制。
- 动作通过公开契约进入目标应用，Hub 不直接操作其数据库或内部服务。

**验收**

- 未配对、错误凭据、未声明 capability、未声明动作四类请求均被拒绝。
- 撤销配对后旧凭据立即失效，且目标应用本地功能不受影响。
- Hub 关闭时目标应用不退出；目标应用关闭时 Hub 只显示不可用，不重试风暴。
- 每个写动作都有请求来源、目标应用、动作 ID、结果与时间摘要，不记录敏感正文。
- 浏览器跨源与 CSRF 回归测试通过。

**回退**：关闭写能力，保留 M1 的只读 Hub 和 M2/M3 的可选增强。

### M5：应用模板与一致性工具

只有前四个阶段证明两个真实应用可运行后，才把「像 Expo 一样派生应用」做成开发工具。

**交付**

- 基于最终 SDK 生成最小应用模板，而不是先把现有 Hertz 全量复制成模板。
- 提供 manifest、能力声明和契约一致性检查。
- 提供独立运行、接入 Hub、Hub 不可用三种开发模式。
- 文档只引用可执行命令与真实模板，不手写无法验证的示例。

**验收**

- 从模板生成一个新的最小应用后，无需修改 Hub 业务代码即可注册并打开。
- 该应用在 Hub 未安装或未运行时可独立启动。
- 模板自身通过类型检查、测试、构建和契约一致性检查。
- 生成结果不包含 Hertz 内容业务、Axiforge 叙事业务、重型 AI 模型或共享数据库。
- 模板的依赖版本与 SDK 兼容矩阵由测试固定。

### M6：按真实工作流增加联动

本阶段不是默认开工项。只有出现至少一个高频、跨两个已接入应用的具体工作流，才选择对应能力。

允许的方向：

- 从 Hertz 内容条目打开 Axiforge 工程，或反向引用来源。
- 跨应用显式动作与任务状态展示。
- 在至少三个应用提供可检索能力后评估统一搜索。

仍不允许：

- 为了联动建立中央业务数据库。
- 让所有应用共享一套内部领域模型。
- 用不可靠的进程内 EventHub 充当跨进程可靠消息总线。

---

## 8. 测试与门禁矩阵

| 风险 | 必须有的事实证据 |
|---|---|
| Hub 成为隐性运行依赖 | 同一应用分别在 Hub 在线、离线、启动后退出三种状态下完成核心流程 |
| SDK 反向依赖业务 | 包依赖图与 import 检查；把业务包从测试 consumer 环境移除后 SDK 仍可测试 |
| 契约破坏旧成员 | 旧 manifest fixture 在 Arborist 全量测试中保持原行为 |
| 共享能力静默降级 | 结果状态、来源和原因可见；故障注入逐类验证 |
| 数据所有权被侵蚀 | 数据库/schema 检查，无跨应用业务表、迁移和 ORM import |
| 独立发布被平台锁死 | Hertz 与 Axiforge 分别构建真实产物，不以 dev 服务器代替验收 |
| 本地端口成为未授权 RPC | 错误凭据、跨源、撤销和 allowlist 测试；真实 HTTP 请求验证 |
| 抽象只服务一个消费者 | Hertz 与 Axiforge 两个真实 consumer 的兼容性测试同时通过 |
| 资源并发造成假红 | 各项目门禁串行执行，并单独记录退出码与测试汇总 |

Hertz 新判据继续遵守成对变异要求：故意破坏独立运行、依赖方向或契约兼容后，对应测试必须变红，再恢复实现。只读源码扫描不能替代行为测试；行为测试也不能替代真实桌面产物验收。

---

## 9. 发布与回退策略

### 9.1 分支与提交

- Hertz 结构性改动走独立分支，遵守 `AGENTS.md`；不得混入当前未跟踪的 `.zcode/`、`app.toml`。
- Axiforge 已有修改和未跟踪目录保持原样，平台化分支不代为整理或提交。
- Arborist 当前工作区状态在实施前重新确认；文档中的历史状态不能代替当时检查。
- 各仓只提交自己的变更；跨仓阶段完成需要分别记录 commit 与门禁证据。
- 不因为总体方案获批而自动获得 push、tag 或发布授权。

### 9.2 回退单位

- M1 回退 Hub 适配，不动 Arborist。
- M2 回退可选 bridge，不动 Axiforge 本地存储。
- M3 回退 AI 分派，不动 Hertz 内容 AI 与 Axiforge 规则引擎。
- M4 关闭写能力，不删除配对前的数据，也不改变应用本地身份。
- M5 模板问题只影响新应用，不回滚已验证 SDK 契约。

任何阶段都不需要数据库回滚，因为方案明确禁止迁移业务数据到 Hub。

---

## 10. 主要风险与控制

| 风险 | 严重度 | 控制方式 |
|---|---|---|
| 把 Hertz 现有单例和内部模块直接包装成 SDK | 高 | M0 先定依赖禁令，M2 用依赖图和两个消费者验证 |
| 平台化演变成重写三个项目 | 高 | 每阶段保留回退，禁止更换 Axiforge 壳和业务存储 |
| Hub 退出连坐其他应用 | 高 | M1 起每阶段执行进程存活验收 |
| SDK 过早庞大且版本难维护 | 高 | 最小类型起步，AI 之后再按需求逐项增加，不为假想应用设计 |
| 统一账号破坏 Axiforge 本地数据归属 | 高 | 第一阶段不接身份；未来只做显式映射 |
| Hertz AI 业务耦合被带入平台 | 中高 | 先移除 Pipeline/Monoline 反向依赖，再提供共享能力 |
| Arborist 与 Hertz 出现两套 supervisor | 中高 | Hub 只消费 Arborist API；Hertz 内容后端仍归其自身生命周期 |
| 本地动作接口未鉴权 | 高 | 写能力延后到 M4，与配对和 allowlist 一起交付 |
| 重型运行时使 SDK 安装成本失控 | 中 | 基础 SDK 零业务与零桌面框架依赖，媒体和模型不进基础包 |
| 现有 Electron 高危版本工作阻塞平台化 | 中 | Electron 升级保持独立改动面，不夹带在 M1/M2；若必须先升级则单独验收 |

---

## 11. 完成定义与暂停条件

### 11.1 平台化第一阶段完成定义

只有 M0–M3 全部满足，才可以称为「Hertz 平台基础成立」：

- 两个真实独立应用使用同一最小契约，其中 Axiforge 使用可选 SDK 增强。
- Hertz Hub 能管理应用入口与状态，且复用 Arborist，没有第二套 supervisor。
- 任一时刻关闭 Hub，其他应用的本地核心功能与数据均不受影响。
- 应用业务数据没有迁移，独立构建产物仍可发布。
- SDK 没有内容业务、桌面框架或数据库依赖。
- 各项目门禁、契约测试、故障注入和真实桌面验收均有证据。

M4–M6 是平台能力扩展，不应被塞进第一阶段以证明「全面」。

### 11.2 应暂停并重新设计的信号

- 新应用接入必须修改 Hertz 内容业务代码。
- Axiforge 离线运行开始要求 Hub 或 Hertz 后端在线。
- SDK 为支持一个应用被迫 import 该应用领域包。
- Hub 开始保存业务表或成为业务数据真相源。
- 第二个消费者出现后，绝大多数契约仍需要应用专用分支。
- 每次普通能力升级都要求所有应用同时升级。
- 平台工作导致现有内容生产或叙事创作的独立产物无法构建。

---

## 12. 评审时需要确认的决策

本规格建议直接采纳以下六项默认值；它们不是实施过程中可以悄悄改变的细节：

1. Hertz 是生态名称，现有内容业务与平台模块在逻辑上分开，但第一阶段不强制改产品名或拆 monorepo。
2. Hub 首先嵌入现有 Hertz 桌面产品作为逻辑模块，Arborist 保持独立进程并作为系统 companion。
3. SDK 先做 TypeScript 最小契约，其他语言通过 manifest/HTTP 接入，不一次性建设多语言 SDK。
4. Axiforge 是第二消费者，保留 Tauri、SQLite、`.axsp` 和全部叙事领域模型。
5. 第一个共享业务能力选可选 AI 文本生成，不选统一数据库、统一账号或 UI 大迁移。
6. M0–M3 构成第一阶段；M4 写操作、M5 应用模板、M6 跨应用联动各自另立实施计划。

评审通过后，下一步只为 **M0 + M1** 编写任务级实施计划；不得同时铺开 SDK、AI、权限、模板和全局联动。
