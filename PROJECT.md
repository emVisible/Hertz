# PROJECT.md —— 当前状态

> 这个文件只回答「现在在哪」。**怎么把「怎么来的」交给别处**：变了什么看 `CHANGELOG.md`，为什么看 `docs/decisions/`，怎么干活看 `AGENTS.md`，历史看 `docs/archive/`。
> 更新时机：里程碑完成、架构变更、发版、重大决策、发现重大风险。**不要为每个小改动更新它。**

## 版本

- 当前版本：**0.40.0** · tag **未打**（0.38.0 = M1、0.39.0 = M2、0.40.0 = M3 前置 + Hertz 健康契约；
  均已合入 `main` 并推送，`feat/arborist-platform` 已删）。
  六处一致：`backend/config.py:APP_VERSION`、`pyproject.toml`、`package.json`、
  `frontend/package.json`、`electron/package.json`（`test_version_drift.py` 守这五处）
  + `uv.lock` 项目自身那条（靠 `uv sync`）
- 上一个已发版：0.37.0（tag `v0.37.0`，2026-10-18）
- 恢复点 tag：`pre-docs-shuffle-2026-10-17`（文档治理前的 `5201377`）

## 当前阶段

**平台化第二期（M2）已合入 `main`；M3 前置（AI 层解耦 + Hertz 自报健康）已交付，版本 0.40.0。** 总体方案见
[`docs/specs/2026-11-01-hertz-platform-refactor.md`](docs/specs/2026-11-01-hertz-platform-refactor.md)；
Hub 的边界与契约见 [`docs/HUB.md`](docs/HUB.md)，取舍见
[`docs/decisions/D-236-hub-is-a-control-plane.md`](docs/decisions/D-236-hub-is-a-control-plane.md)。

已落地：`arborist/` 源码进仓（基线 `820d79b`，**独立 pnpm 项目 + 独立门禁**）、
`backend/hub/` + `/api/hub` 两个端点、`/hub` 页面、依赖禁令的行为级判据、
跨语言契约夹具 `fixtures/platform/`、**最小 SDK `@arborist/sdk`**、`[hertz]` 段的真实语义
（注册表解析时校验 + 随 `AppView` 走到 Hub 显示能力徽标）、**Axiforge 首次接入**（`app.toml`
+ 可选桥接）。

**M3 前置（2026-12-16，0.40.0）**：`backend/ai/**` 不再 import `backend.pipeline` / `backend.monoline`
（洞察后缀 / 标题清洗 / kokoro 连接器三个端口在组合根注入，D-238）；Hertz 自己的 `app.toml` 补上
`[hertz] contract = 1 / capabilities = ["health"]`，后端新增 `/api/arbor/status` 实现该健康契约。

**下一步是 M3 本体（第一个共享能力：可选 AI 文本生成）**。M4 的写操作授权、M5 模板、M6 联动各自另立计划。

活跃主线：`main`。Electron 大版本升级仍是独立高危待办。

## 最近变更

| 提交 | 变了什么 |
|---|---|
| **本轮** | **M3 前置 + Hertz 自报健康（0.40.0）**：`backend/ai` 与内容业务解耦（端口注入，D-238，判据 4 条）；`/api/arbor/status` 契约 + Hertz `app.toml` 声明 `health` |
| `f21e7d7` | **平台化 M2**（已合 main）：`arborist/sdk`（零依赖契约 + 校验器，21 条判据）、`[hertz]` 段落地（注册表解析时校验、`AppView.hertz`、Hub 显示能力徽标）、Axiforge 的 `app.toml` + 可选桥接（10 条判据，导入无 I/O、不重试、两态核心创作一致）；变异 5 组全红（D-237）。版本 0.39.0 |
| `9aa2202` | **平台化 M0+M1**：Hub 只读接入 Arborist（`/api/hub` + `/hub` 页）、`arborist/` 进仓但独立发布与独立门禁、依赖禁令做成 import 阻断判据、契约夹具三方共享；判据 47 条、成对变异 8 组全红（D-236）。版本 0.38.0 |
| `72a551f`…`7313b00` | **仓库清偿批次**（6 提交，三路审计驱动）：P0 卫生清偿（说谎注释/死代码/mdcore 出口收窄/测试 4 删 2 放松）→ monoline ffmpeg 样板收敛 + concat 下沉 → registry tick 合并 → MD_STUDIO.md 叙事压缩（524→477 行）→ **pytest 全量 256s→120s**（字体子集替身 + ffmpeg marker 快速档 96s） |
| `7d33b3d` | 字幕重复短语是 ct2 解码退化——参数+折叠+密度三层护栏（D-234） |
| `0.37.0` | **发版**：六处版本对齐、CHANGELOG 收口、产物级门禁 `release-check.sh` 全绿 |
| `fdee85a`…`1feff84` | **文档体系治理**（6 提交）：活跃文档 6,819 → 1,887 行；历史 5,186 行进 `docs/archive/`（含状态头）；决策改一决策一文件；新增 `AGENTS.md` / `PROJECT.md` / `docs/README.md`；`webui.sh` 归位 `scripts/`；门禁新增**文档链接检查**（第 1 步，9 步制） |
| `5201377` | `data/runtime.yaml` 的陈旧默认值钉子——"日志搬家"从未生效，附 D-231 取证更正 |
| `b1ca205` | 判"内容变没变"改用内容签名（`.size` ≠ 内容），附 D-232 |
| `d390832` | 微信/知乎：`---` 右居中、标题被拆行（富文本编辑器不是浏览器） |
| `cd9c139`…`f1e4bca` | 启动期愈合逐条隔离、日志脱敏、版本号对齐、dev.sh 端口自复活刹车 |

恢复点 tag：`pre-docs-shuffle-2026-10-17`（治理前的 `5201377`）。

## 门禁现状

`bash scripts/verify.sh --quick`（2026-12-16）**M3 前置之后各段读数**：

- **绿**：文档链接 → ruff → pytest **910（2 分 7 秒）** → mdcore tsc → mdcore **441** → 前端 tsc
- 前端 vitest **388/388**（这次 4 worker 也过了，29 秒）；前端 build 在沙箱里被 safe-delete 守卫
  拦（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`，环境问题不是代码）——关沙箱重跑 **通过**（13s）
- 排版基线 18 张 `--quick` 跳过
- Arborist 独立门禁：`typecheck` / `test`（**69 条** = Lifecycle 48 + SDK 21）/ `build` **全绿**
- SDK 独立门禁：**21 条**全绿
- Axiforge（第二消费者，另一仓、已自行提交）：`tsc -b`、`vitest run`（桥接 10 条）、`oxlint`、`vite build` 全绿

日常快速迭代：`uv run pytest -m "not ffmpeg" -q`（真 ffmpeg 家族分层）。

## 已知风险

| 风险 | 状态 | 依据 |
|---|---|---|
| **Electron 37.10.3 有 36 条真实 CVE**（11 high / 20 moderate） | **未修**，需独立改动面 | `docs/decisions/README.md` 的审计结论；清零需升到 ≥41.10.6 |
| 「打开应用约一分钟后机器卡死」 | **未复现**。当前 dev 栈连续运行 CPU ≈0%、零自发重启。最可能是当时全量 pytest 与 dev 栈 + Postgres 同时在跑——**仍是推测** | D-231 |
| 微信/知乎粘贴观感 | 结构判据全绿，**实际编辑器排版只有用户能确认** | `docs/MD_STUDIO_TEST_SHEET.md` |
| 素材「音频比画面长」 | **全族已修**（assemble/cover/phash/compose 四处）。素材侧仍会产生这种文件，现在它只会让成片变短，不会再变成黑屏、黑封面或丢哈希 | `backend/pipeline/producers/assemble.py` 与 `CHANGELOG` |
| 机翻字幕重复短语 | **已修**（解码参数 + 折叠 + 密度截断三层，D-234）。**已产出的坏字幕不会自愈**——重跑该条 `retranslate` 才换新；阈值 0.35 依赖当前模型分布，换模型须重测两族密度 | `tests/test_translate_engine.py`（13 条，五组变异） |
| 旧日志 `logs/`（15MB） | **已清理**（09:51 后停写、0 跟踪文件） | 日志改道 `data/logs/`；`mdsea/` 48MB 参考材料已移出仓库到 `~/Code/_refs/` |
| 平台化到 M2 + M3 前置 | **能力边界，不是缺陷**：Hub 只读 + 只有 `open` 一个动作；能力只有声明/展示没有调用，没有配对鉴权、没有跨应用联动。新应用接入仍需手写 `app.toml`，且动作白名单要人工加 | `docs/HUB.md` §7、D-236/D-237/D-238 |
| Arborist 依赖装不进根 workspace | **已知代价**：`arborist/` 是独立 pnpm 项目，`verify.sh` 不覆盖它；换机器验收要单独跑三件套（`--ignore-workspace`，踩坑记录在 `AGENTS.md` §3.14） | D-236「代价」 |

## 待办（谁手里）

**你（需要人工）**
- 走一遍 `/hub` 页的观感：Arborist 开着（有成员、有降级、有能力徽标）与关掉（不可达）两种状态——
  自动化只证了「三态说得清」，排版与密度只有人眼能确认
- 走一遍 `docs/MD_STUDIO_TEST_SHEET.md`，重点是微信/知乎粘贴观感与四个导出按钮
- 注册 Reddit OAuth 凭证并填进设置页——情感文字产线可能是它的先决条件
  （`docs/ROADMAP.md`「已知缺口」有量化依据：全库 selftext 0/5281 非空）
- 定 Electron 大版本升级的排期
- 合规词表调校（`packages/mdcore/src/compliance/wordlists.ts`，红线是主编口径）

**我（等点单）**
- **M3：第一个共享能力（可选 AI 文本生成）**——前置（AI 层与 Pipeline/Monoline 解耦）已完成（D-238）；
  Axiforge 侧走 `draftDeps`，失败必须保留规则降级与 `degradedFrom` 可见提示
- **monoline 编辑卡顿（产品侧）**：每编辑一拍触发 17.8MB VF 字体真子集化，实测 4.8s 纯 CPU/次——测试侧已替身，产品侧待修（字形集缓存/静态实例化，见 CHANGELOG 2026-10-25 条目）
- **PlansPage 状态重组（37 个平行 useState → 按 8 实体对象化）**：页面零测试护栏，动前先补最小行为测试
- Electron 37 → 41+ 升级（壳 + 打包 + 全回归）——高危待办
- 正文回填 `backfill-selftext.py`：就绪但要一台能出网的机器（reddit 全域 000）
- MD Studio 候选下一步：图床、掘金/头条、反向导入（排序见 `docs/MD_STUDIO_UPDATE_PLAN.md` §5）

## 规模数字（改动后应重新核对）

跟踪文件 **945**（含 app.toml）· 顶层目录 12（`arborist/` `fixtures/`）· 根级 md 5 ·
pytest **910** · mdcore **441** · 前端 **388** · Arborist/SDK 合计 **69** · Axiforge 桥接 **10** ·
排版基线 18 张 · 门禁 9 步 + Arborist 独立门禁 3 步 + SDK 1 步
