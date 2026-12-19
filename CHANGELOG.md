# Changelog

本项目所有显著变更都将记录在此文件。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

> **读法**：本文件只写「变了什么」。「为什么」在 `docs/decisions/`，「现在在哪」在 `PROJECT.md`，
> 「哪份文档是哪个事实的权威」在 `docs/README.md`。
> **历史条目里的路径按当时原样保留**（2026-10-17 的目录治理只改活跃文档的引用），要找现在的位置请查 `docs/README.md`。

## [Unreleased]

（暂无）

## [0.42.0] - 2026-12-19

**M4（D-240）：Hub 写操作授权——配对凭据 + `(arborist, actions, open)` allowlist + 审计摘要 + 撤销 + CSRF 防线。**

- Hub ↔ Arborist 首次配对：Hub 生成随机凭据（32 字节 urlsafe）→ Arborist `/api/pair` 只存
  sha256 哈希（`~/.arborist/pairings.json` 0600）；Hub 存明文于
  `<data_dir>/platform/pairings.json`（目录 0700 / 文件 0600）；API 永不回显凭据
- 动作 allowlist 三元组 `(executor app, capability, action)`，当前唯一项
  `(arborist, actions, open)`；SDK 接受 `actions` 能力 v1，Arborist 自身 manifest 声明它；
  Hub 每次动作前读新鲜快照校验声明（未声明 `capability_not_declared` 零外呼）
- 鉴权分层语义：本地未配对 → HTTP 401 `pairing_missing`（零外呼）；对端拒绝凭据 → HTTP 401
  `pairing_invalid`（动作只打一次）；写端点缺 `X-Hertz-Hub: 1` 或外源 Origin → HTTP 403
  `request_forbidden`；未声明动作/能力仍 200+body（契约范围问题）
- 撤销 `DELETE /api/hub/pairings/arborist` 先让对端删哈希再删本地；对端不可达保留本地并回 503
- 审计：`<data_dir>/platform/audit.jsonl`（0600）每次动作尝试一行
  `{ts, source, target, action, status, reason?, executor?}`，不含请求体/凭据/路径；
  `GET /api/hub/audit?limit=` 读回摘要
- Arborist 写动作要求 `X-Pair-Client` / `X-Pair-Credential`（`X-Arbor: 1` 仍作 CSRF 防线）；
  自身门户用每启动注入 HTML 的内存同源令牌，不持有 Hub 凭据；只读 `/api/apps` 不受影响
- 前端：Hub 页新增配对状态条（配对/撤销）、`hubApi` 写操作统一带 CSRF 头、
  401/403 错误按 reason 码提示（配对内容见 `docs/HUB.md` §3.4）
- 新增判据：backend +19（`test_hub_authorization.py` 16 + `test_hub_client.py` 3）、
  Arborist +9（`pairing.test.ts` 5 + `httpapi.test.ts` 3 + 契约 1）、SDK +1、前端 +4；
  成对变异 9 组全红（D-240）
- **发版修复**：`hertz.spec` 的 hiddenimports 还写着 M3 前置前的旧路径
  `backend.ai.providers.kokoro`（已迁至 `backend.monoline.kokoro_provider`）——PyInstaller 对找不到的
  hidden import 只打 ERROR 仍构建成功，固化包切 Kokoro 才 ImportError。已更正，并新增
  `tests/test_packaging_hygiene.py::test_spec_hiddenimports_point_at_real_modules`（spec 里登记的
  每个 `backend.*` 模块必须可解析）
- **范围**：只授权已证明的 `open`（者 Arborist 既有受控动作），不给目标应用新增动作端点；
  配对初始化无交互确认 UI（回环 + `X-Arbor` + 冲突保护）

## [0.41.0] - 2026-12-16

**M3 部分交付（D-239）：第一个共享能力 `ai-text` v1（提供方 + 契约 + SDK 解析器）；
Axiforge 消费方支线因它自己的 ADR-031 不适用。**

- 新增 `POST /api/capabilities/ai-text`：messages → text（内容无关）。`TaskRouter.generate_text`
  只走通用 `_collect` 路径，不拼人设/洞察/内容提示；成本仍记 Hertz 自己的 `ai_calls`
  （caller=`capability:ai-text`）；响应带真实来源 `provider` / `model`
- 线格式四态 + 五类故障各自 reason：未配置（unavailable）/ 超时 / 凭据错误 / 契约不兼容 /
  业务执行失败；另有 invalid_request 与客户端侧 malformed_response / unreachable。HTTP 永远 200
- 类型化 `ProviderNotConfiguredError` / `ProviderCredentialError`（OpenAI 兼容 provider 对
  401/403 立即抛凭据错误）；适配器用 `asyncio.wait_for` 强制超时；错误 detail 抹掉
  Bearer / sk- / api_key= / URL 内嵌凭据并截断——密钥不进响应/日志/manifest/Hub 快照
- SDK：`CAPABILITIES` 接受 `ai-text` v1；新增无传输的 `parseAiTextResponse` 与契约类型；
  共享夹具 `fixtures/platform/ai-text-examples.json` 被 pytest 与 SDK vitest 同读
- Hertz `app.toml` 声明 `["health", "ai-text"]`；`/hub` 能力徽标补 `ai-text` 中英文案；
  Hub 夹具的 hertz 成员补 `[hertz]` 段 + 密钥字段不转发判据
- **偏离（必须记）**：Axiforge 于 2026-11-25 采纳 ADR-031「工作台不接 AI」，删除
  `draftDeps` / `localLlm` / 后端 LLM 路由；M3 面向 Axiforge 的两条验收不适用、未实现，
  不宣称 M3 全量通过。契约与现状见 `docs/CAPABILITIES.md`
- 新增判据：backend 17 条（`test_ai_text_capability.py` 16 + Hub 密钥 1）+ SDK 18 条；
  成对变异 7 组全红（D-239）

## [0.40.0] - 2026-12-16

**M3 前置（D-238）：AI 适配器与内容业务解耦；Hertz 作为第一个成员自报健康。**

- `backend/ai/**` 不再 import `backend.pipeline` / `backend.monoline`：洞察后缀、标题清洗、
  kokoro 连接器三个端口从 `backend/ai/ports.py` 注入，组合根（`ServiceRegistry.initialize`）接线
- `KokoroProvider` 移入 `backend/monoline/kokoro_provider.py`（monoline 融合域）；TaskRouter
  的 TTS 分派改为 `tts_providers` 注册表，未知协议显式报错而不是静默落到 `edge_tts`
- 判据 4 条：AST 扫 `backend/ai` 含函数内 import + import 阻断器子解释器 + 组合根接线断言 +
  未注入端口的中性默认；变异 2 组全红（D-238）
- 新增 `GET /api/arbor/status`（Arborist 状态契约：`state`/`line`，本地检查、不探网络、<1KB，
  DB 故障映射 `error`、其余检查项异常映射 `degraded`）；Hertz 自己的 `app.toml` 补
  `[hertz] contract = 1 / capabilities = ["health"]`——第一个成员首次真正声明能力

## [0.39.0] - 2026-11-01

**平台化第二期（M2）：最小 SDK + `[hertz]` 段落地 + Axiforge 接入。契约从「夹具」变成「可校验」。**

- 新增 `arborist/sdk`（`@arborist/sdk`）：词汇表、四态 `CapabilityResult`、契约协商、manifest
  校验器。**零运行时依赖**，不含 fetch/fs/child_process——传输归应用自己选（D-237）
- `[hertz]` 段有了语义：`contract`（整数、只增不改）、`entry`（应用内绝对路径）、`capabilities`
  （只接受 `health`/`deep-link`；`notify`/`files`/`ai-text` 是预留，用专门原因码拒绝）
- 注册表**解析时**就校验：坏清单变成解析错误（错误串带 `app=` 与 `capability=`），
  不再等到有人打开 Hub 才发现；解析结果随 `AppView.hertz` 走到 Hub，`/hub` 页显示能力徽标
- Axiforge 首次接入：仓根 `app.toml` + 可选桥接（声明身份/入口/能力；导入无 I/O、
  一次调用一次请求、探测失败不影响核心创作与 `.axsp` 往返）
- 旧 manifest 一律照旧工作：没有 `[hertz]` 段是**合法状态**，只登记不增强

### 平台：最小 SDK（M2）

- `arborist/sdk/src/`：`contract.ts`（词汇表 + 四态 + 协商）、`validate.ts`（校验器，读与判分离）、
  `index.ts`（唯一出口）。`package.json` 无 `dependencies`、无 `peerDependencies`
- 判据 21 条：`dependency-guard`（依赖为空、源码只许相对 import、无 fetch/fs）、
  `manifest-validate`（旧清单合法、未知/预留能力、深链入口、契约更新、坏形状不抛异常）
- 三个消费者各一个垫片接源码（`arborist/src/shared/sdk.ts`、`frontend/src/core/arboristSdk.ts`、
  Axiforge `apps/web/src/shared/platform/arboristSdk.ts`）——为什么不走包依赖见 D-237
- `arborist/vitest.config.ts` 把 `sdk/tests` 并入同一条门禁：`pnpm test` 跑 69 条
  （Lifecycle 48 + SDK 21），避免 SDK 以「这次没动它」为由被跳过

### 平台：`[hertz]` 段与 Axiforge 桥接（M2）

- 注册表：`parseManifest` 调 `validateHertzSection` + `readHertzSection`；`AppView` 增加可选
  `hertz`（只加不改，旧成员的该字段是 `undefined`）
- Hub：`/api/hub/apps` 转发 `capabilities` 与 `entry`，但只做形状约束（字符串、≤8 项、≤40 字符、
  路由必须以 `/` 开头）——能力词表不在 Python 侧再抄一份
- Axiforge：`app.toml`（`com.axiforge.desktop`、`/studio/projects`）+ `arboristBridge.ts`
  （`probeHub` 单次 800ms 探测、四态返回、永不抛）+ 10 条判据（导入无 I/O、不重试、
  两种 Hub 状态下规则引擎产出逐字节一致）
- 成对变异 5 组全红（预留能力判成未知 / SDK 引 react / 注册表跳过校验 / 伪造默认能力 / 桥接重试）

## [0.38.0] - 2026-11-01

**平台化第一期（M0+M1）：Hub 是控制面，不是运行时；Arborist 源码进仓但独立发布。**

- 新增 `backend/hub/`（contract / client / service）与 `/api/hub/apps`、
  `/api/hub/apps/{name}/{action}` 两个端点：只读消费 Arborist、只派发 `open`、四态判别联合
- 新增 `/hub` 页面与导航项：成员、状态、入口、未注册计数；**读不到就说读不到**，不渲染空列表
- 平台边界从注释变成判据：`backend/hub/**` 在装好 import 阻断器的子解释器里 import，
  碰任何业务模块就 ImportError（含 `sqlalchemy`/`alembic`）
- `arborist/` 落库 + 三方共享契约夹具 `fixtures/platform/`（旧 manifest、带 `[hertz]` 的 manifest、
  `/api/apps` 快照）；Arborist 不并入根 pnpm workspace，作为独立门禁
- 版本 0.37.0 → 0.38.0（六处对齐）；`docs/API_INVENTORY.md` 重生成（顺带修回一处手工追加导致的乱序）

### 平台：Hertz Hub 接入 Arborist（M1）

- 后端 `backend/hub/`：`contract.py`（四态 + 11 个 reason 码 + 动作白名单）、
  `client.py`（只连回环、带 `X-Arbor`、**一次调用一次请求**、失败一律收敛成结果不抛异常）、
  `service.py`（映射 Arborist 的 `ListResult`，裁掉绝对路径与 icon，单条坏成员只降级）。
- 前端 `pages/hub/`：三种状态各有各的呈现——能读到、读到一部分（点出解析失败的清单）、
  读不到（说明原因并声明内容功能不受影响）。`unavailable` 不许被画成空列表。
- 配置 `hub_enabled` / `hub_arborist_url` / `hub_timeout_ms` / `hub_self_app`；默认值对齐
  `~/.arborist/config.toml` 的 8790。写能力的配对与审计属 M4，本次**不开口子**。
- 判据 49 条（backend 37 / frontend 8 / arborist 4），成对变异 10 组全红。
  取舍与代价见 D-236，契约与边界见 `docs/HUB.md`。

### 平台：依赖禁令、共享契约夹具与独立门禁（M0）

- 依赖方向做成可执行判据：`tests/test_platform_boundaries.py` 在子解释器里装 import 阻断器后
  import `backend.hub`，并带对照组（`backend.pipeline` 必须导不进来）——空结果≠不存在。
- 夹具 `fixtures/platform/`：`arbor-apps.json` 被 pytest 与 arborist 的 vitest **同时**读取，
  谁改形状另一侧立刻红；`app-legacy.toml` / `app-with-hertz.toml` 钉住「旧清单继续可解析」。
- Arborist 门禁独立：`ELECTRON_SKIP_BINARY_DOWNLOAD=1 pnpm install --ignore-workspace`
  后跑 `typecheck && test && build`（44 条测试）。`--ignore-workspace` 不能省——根目录有
  `pnpm-workspace.yaml`，pnpm 会一路向上找到它，把这次安装当成「装 Hertz 工作区」。

### 机翻复读护栏二轮校准——判据上线当场抓出自己的 typo，阈值夹缝重测

- 清洗正则补两个真缺失字符：噪声集 `（）\(）` → `（）\(\)`、`〈><>` → `〈〉<>`——
  新判据第一次跑就抓出来（正则字符类逐字符核对）。
- `_longest_clean_prefix` 最短保留 8 → 4 字（8 会把回声尾巴整条放回）。
- 阈值 0.35 按归一化口径重测夹缝：正常句上限 0.340（生产 cue18）· 可见墙 0.424 ·
  事故折叠 ≥1.600；初版「13/41」任何口径不可复现（实测 4/41），从注释删除。
- 判据 13 → 16 条；九组成对变异全红（清单见 `docs/decisions/README.md`）。详见 D-234。

### 字幕不再堆叠/越界：ASS 预折行 + retranslate 零字幕修复

- `srt_to_ass` 出口按像素预算预折行（`\N`）：libass 对**无空格中文不折行**（WrapStyle
  三种实测同一张图），句块叠行、两端被裁是生成侧缺陷。可用宽 = 画面 − 左右 40px，
  ASCII 连写整块、中文随处可断，超 4 行截断标 `…`（与 PNG 降级通道同口径）。
- retranslate 不再预转 ASS、直接交 SRT：compose 按真实出片尺寸重跑 `srt_to_ass`，
  喂预转的 `.ass` 会被当 SRT 解析出 **0 条 Dialogue**、空壳覆写好字幕（实测往返一次
  只剩 14 行）；顺带修掉 PlayRes 错坐标系、publisher 把 ASS 当 `subs.srt` 拷走。
- `srt_to_ass` 遇 ASS 输入直接抛错（绊线）；compose 字幕转换失败改 `logger.warning`
  （失败可见）。详见 D-235。

### 内务：pytest 结构提速——全量 256s → 120s，快速档 96s（853 条一条不删）

- **真凶**：monoline 端到端每次改文本都真跑 17.8MB NotoSansSC VF 字体子集化，
  实测单次 **4.8s 纯 Python CPU**。api/recompose/service 三文件改用 `stub_font_subset`
  替身（写占位 woff2；真子集正确性仍由 test_monoline_assets 独立守护）——同族测试
  ~146s → 4.5s。**产品侧同款缺陷仍在**：用户每编辑一拍就同步卡 4.8s，见 PROJECT.md 待办。
- FakeHF 渲染档位压到最低（160x120/6fps/ultrafast；消费方只探流与时长，无画质断言）。
- 注册 `ffmpeg`/`slow` marker；真 ffmpeg 家族（producer_assemble/media_stream_duration/
  channels_v022）可被 `-m "not ffmpeg"` 跳过（快速档 777 条 / 96s），门禁语义不变仍全量。
- 7 处轮询等待 0.2/0.3s → 0.05s（deadline 不动）。

### 内务：MD_STUDIO.md 修复叙事压缩为当前事实

- §4 内 11 段「切片 N」修复叙事（"早先是 bug → 现在修好"的旅程）压缩为当前行为 +
  约束 + 判据指针；排障过程归 CHANGELOG 与 git 历史。524 → 477 行，约束与判据全部保留，
  文档链接门禁通过。

### 内务：registry tick 节流样板合并 + 影子默认值收掉

- `_integrity_tick/_collect_tick/_auto_publish_tick` 三份「取间隔→判断→落时间戳」
  八行样板合并为 `_interval_due`（先占后跑语义原样保留，含 publish 的 `or 5` 特例注释）。
- `getattr(settings, …, 默认值)` 影子默认值 6 处收掉（backup_enabled、五项 pipeline_*/telegram
  配置在 config.py 均有同值声明）——改 config 默认时不会再被 getattr 兜底静默漂移。

### 内务：monoline 域 ffmpeg 样板收敛（四处→一处）+ concat 块下沉

- 四份手写 exec→communicate→rc→raise（runner 与 recompose 的 concat、audio_mix 的
  bgm mix、路由封面抽取）收敛为本域 `monoline/ffmpeg.py::run_ffmpeg`；错误尾
  400/300/200 三种漂移归一。pipeline 的 `_run_cmd`（取消/超时语义）刻意不跨域引入。
- `concat_narration`（concat.txt → 无损拼接 → timings 落库回写）下沉到 runner，
  `run_assemble` 与 `recompose._reconcat` 共用，12 行重复块消除。
- 封面抽取补上「rc=0 但无产物」的显式 500（原先与 rc!=0 合并在一个静默判断里）。

### 内务：仓库卫生清偿——注释改真、死代码删除、小样板收敛、测试去冗

- 注释与代码对齐：`telemetry.timed_tick`、registry `_timed` 与 4 处 tick 注释的「失败吞掉」改为
  「记录后原样上抛」——调度器存活本就靠 APScheduler executor 接住 job 异常（executors/base.py）。
- 删死代码：`monoline/tts_zh.py` 的 `_TTS_CACHE/MODEL/VOICES`（注释自认不再使用、全仓零引用）。
- mdcore 公共面收窄：`cjkNumeral/tokensToIR/inlinePlain/headingAnchor/decoPreset` 退出包出口
  （frontend 零消费；内部测试改从定义模块 import）。
- 小重复收敛：`api/client.ts` postForm 复用 `request`；`pipeline/helpers.py` 两份嵌套 `unlink`
  合并为 `_unlink_variants`；`PipelineSection.tsx` 行首空格（全仓唯一格式逃逸）。
- 测试 857→853：删 4 条已被权威判据文件逐分支覆盖的冗余（localize×2 / download_one / rss_vreddit）；
  2 处脆断言放松为性质断言（ASS Style 只守 Alignment+MarginV；直发模板只守 passthrough）。
- 文档漂移修正：AGENTS.md 不变量 6 的 signed_url 判据指向 `tests/test_download_resilience.py`；
  pytest 计数对齐 853。

### 修复：机翻字幕出现「正在 正在 正在」式重复短语（解码退化）

- **症状**：流水线翻译的字幕里有大量冗余重复中文短语（现场「正在」×120、「看不见」×200），
  源 `asr.srt` 干净——逐层剥离确认重复来自 `translate_batch_local` 的**原始返回**。
- **机制**：ct2 默认解码（`repetition_penalty=1, no_repeat_ngram_size=0,
  max_decoding_length=256`）在 Opus-MT en→zh 上退化，11 条源文 10 条超标（正常句子也复读），
  长段落还被 256 token 截断在循环半途。
- **修法**（`translate_engine` 出口，字幕/旁白两条路径一并覆盖）：`no_repeat_ngram_size=3 +
  repetition_penalty=1.5` + 按最长源文动态 `max_decoding_length`；出口再两道兜底——精确循环
  折叠（≥3 连留 1、同字 ≥5 连留 1）、4-gram 密度 ≥0.35 截到最长干净前缀并按词边界收口。
- 判据 `tests/test_translate_engine.py`（13 条，含跑真实模型的端到端），五组成对变异实测打红：
  参数退回默认 → 1 red；折叠空操作 → 1；阈值调高到 10 → 3；阈值调低到 0.30 → 2；密度无差别
  计数 → 1。阈值 0.35 是量出来的：手写正常句 0.000、真实机翻中等输出 0.314、事故样本折叠后
  最低 1.600。详见 D-234。

### 修复：合集成片后半段整段黑屏（容器时长骗过了产物校验）

- **症状**：合集（多素材编排）制作完成后，成片**后半段整段黑屏**。文件在、体积正常、
  时长正常，只有后半段没有画面。
- **机制**：第 2 段素材的**音频比画面长 8 秒**（实测 `data/pipeline/2026-10-11-01/raw.mp4`
  视频 14.7s / 音频 22.7s）。合成链按「容器时长」累加 xfade 的 offset，而容器时长取的是
  **最长那条流**（通常是音频）——offset 一旦越过「已拼好的画面长度」，ffmpeg 的 xfade
  **不报错，只是停止延长视频**；同批 offset 的 acrossfade 音频链没有这个约束、照常走完。
  于是成片 `容器 89.6s / 视频流 45.7s`，后 44 秒一帧都没有。
- **第二层洞：产物校验也只读容器时长**，所以它报「89.6s 成功」——缺陷被伪装成了成功。
- 修法三处：`_probe_segments` 分开探测**视频流/音频流**时长（新增 `probe_video_duration`）；
  offset 按**视频**累加；每段音频钉到该段画面长度（长截短补）。产物校验改为盯
  **视频流**时长，短于期望即抛错而不是交付。
- 判据 4 条（端到端查视频流 / 音画等长 / 校验会抛错 / 纯逻辑），三组成对变异实测打红：
  offset 退回容器时长 → 2 red；去掉视频流校验 → 1 red；音频不再钉长 → 1 red。

**同族三处一并修**（都问了容器而不是流，问错的对象是同一个）：

- `cover.extract_random_cover`：取帧点按容器时长算，素材音频长 8 秒时**约 35% 的概率
  抽到画面末尾之外** → 封面是一张黑图，文件正常、无报错。
- `phash.compute_phash`：25% 处 seek 同样可能越过末帧 → **哈希静默算不出来**。
- `compose.compose_video`：`target` 同时是字幕右界、图片段长度与末尾补齐长度。
  更深一层——**原声轨压根没被 atrim 到 `target`**（旁白/BGM/静音三条都裁了），
  于是成片音频恒等于素材音频长度：实测画面 2s 的素材合成出 **2s 画面 + 10s 音频**，
  多出的 8 秒没有画面，字幕正好排在那里。

判据 `tests/test_media_stream_duration.py`（9 条），三组成对变异实测打红：
cover 退回容器时长 → 红；phash 退回容器时长 → 红；compose 的 target 退回容器时长 → 红；
compose 的原声轨不 atrim → 红。写 compose 那条时踩了个坑：一版判据量的是**成片视频流
长度**，而缺陷实际撑长的是**音频**，改回量两条流之差才红——**判据测错了东西，
等于没有判据**。

## [0.37.0] - 2026-10-18

**排版工作台补齐四项能力，两处真实缺陷定性，一套可交接的文档体系。**

- Shiki 二次 pass 与 7 套代码高亮预设（首屏观感与原配色同源）；Mermaid 图表；
  PDF 与独立 CSS 导出；排版基线扩到 18 张
- 微信/知乎粘贴修好：分隔线右居中、标题被拆行（富文本编辑器不是浏览器）
- 两处缺陷定性：**「2806 次重启风暴」证伪**（那是 pytest 自己造 app），并由此挖出
  `runtime.yaml` 静默压过类默认值；**判同看的是数量而不是内容**，导致改完 Mermaid 图
  画布不响应
- 文档体系治理：新增 `AGENTS.md` / `PROJECT.md` / `docs/README.md` 三个入口，历史文档
  归入 `docs/archive/`，决策改一决策一文件，门禁新增文档链接检查


> 本节只写**变了什么**；「为什么」在 `docs/decisions/`，判据在代码与测试里。发版时收成版本号并打 tag。

### 修复：公众号/知乎粘贴——分隔线右居中、标题被拆成多行

- 新增 `platform/editorCompat.ts`，微信与知乎同规格复用：分隔线改
  `section[text-align:center]` + 内层 `inline-block`（编辑器不吃 auto 外边距）；
  标题内的 inline-block 拍成 `inline`，自身是 inline-block 的药丸标题不动。
- 判据 9 条（wechat 7 + zhihu 2）打在**产物 HTML** 上；成对变异 5 red。
  mdcore 426 → 435，排版基线 18 张不变。人工验收见 `docs/MD_STUDIO_TEST_SHEET.md`。
- 沉淀：富文本编辑器不是浏览器——规则与判据见 `AGENTS.md` §3.4。

### 修复：启动期愈合不再被一条坏数据连坐

- `_heal_legacy_plans` 的 `try/except` 从 for 循环外挪进循环内：单条
  `phase_order == []` 旧计划不再让整批愈合作废、不再每次启动刷一条带栈记录
  （此前日志里有 1320 条）。**不自动改写**——空 phase_order 是要人工判断的语义问题，
  静默补全会掩盖数据损坏。判据 `tests/test_heal_plans.py`（含成对变异）。

### 修复：日志侧密钥脱敏 + 测试日志隔离 + 版本号对齐

- 新增 `infrastructure/redact.py`：凡落盘的外部文本一律先过 `redact_secrets()`
  （保留键名与 `Bearer ` 前缀，只换值）。API 侧早就只回异常**类名**并有测试守住，
  日志侧写的是 `str(exc)` 原文——那条通道的宽度此前由**异常作者**决定。
  顺带修同类的第二处：签名直链 query 里的凭证（此前截断 64 字符就写进了运行日志）。
- 测试不再污染生产日志：`log_dir` 改 `data/logs`，conftest 显式设 `HERTZ_LOG_DIR` 兜底。
- `APP_VERSION` 对齐 `0.36.0`（此前停在 0.35.0 而包版本已 0.36.0，排查时日志版本号先把人带偏），
  由 `tests/test_version_drift.py` 守四方一致。

### 工程：`scripts/dev.sh` 加端口自复活刹车

- pid 消失后给一个观察窗，端口又有人在听才判定"外部在重启它"，计数达阈值打印诊断并非 0
  退出；没人拉时行为完全不变（仍是整体退出、exit 0）。
- 该刹车当初被一份**误读**的日志触发过（"2806 次启停"其实是 pytest 造 app，见 D-231）。
  刹车本身留着——它兜的是重复启动 / 遗留包装进程，只是不再拿那个数字当证据。

### 修复：`data/runtime.yaml` 的陈旧默认值钉子——"日志搬家"其实从未生效

- `settings` 是 `_EffectiveSettings` 代理，**runtime.yaml 里的值压过类默认值且不报错**；
  设置页存的是表单全量快照，10-12 就把旧默认 `log_dir: logs` 写了进去，于是改了的
  默认值被自己的历史钉死，而 pytest 与 `verify.sh` 全绿。
- 读时丢弃被取代的旧默认（`_LEGACY_RUNTIME_VALUES`，不回写用户文件）；写时不再把
  等于默认值的路径字段存成覆盖（`_prune_redundant_path_defaults`）。
- 判据 `tests/test_runtime_path_pinning.py` 11 条，三组成对变异（2 / 3 / 4 red）。
  真机验证：`data/logs/hertz.log` 开始写入，旧 `logs/hertz.log` 停止增长。
- 为什么与代价见 [`D-231`](docs/decisions/D-231-runtime-yaml-stale-pin.md)。

### 修复：编辑 Mermaid 图后画布不响应

- 宿主判"内容变没变"原本比 `cache.size`，而 cache 的键是源码哈希——改一个字块数不变
  而键变了，旧 SVG 就一直挂在画布上。新增 `mermaidCacheSignature()`（排序后的
  `键:SVG长度`），宿主改用之。
- 判据 mdcore 6 条 + 前端 1 条源码级守卫；三组成对变异（1 / 1 / 2 red）。
  为什么与代价见 [`D-232`](docs/decisions/D-232-cache-signature.md)。

### 完善：代码高亮升级 Shiki + Mermaid + PDF/CSS 导出（P1-3/P1-5/P2-2/P2-4/P2-5）

- **Shiki 二次 pass**：hljs 同步产物先在，异步升级为 token 精度，产出仍是内联色。
  `shiki/core` + JS 正则引擎（不给离线桌面端引入 WASM 装载链路），只在稿子里真有
  代码块时按需装载；失败/语言不在包内 → 保留 hljs 产物且不外抛。
- **代码高亮预设（P1-5）**：7 套预设走 `codeTheme` token（随稿 overrides 落库），
  设计器可切。默认 `auto` = GitHub 口径，**首屏观感与原配色同源**。
- **排版基线加"代码专属"5 张**：整页图里代码占比太小，换引擎的差异仍在 0.5% 阈值内
  ——判据等于没接上；补图后同样变异让 5 张转红（1.19%~2.87%）。
- **Mermaid 图表**：```mermaid 围栏渲染为 SVG（`htmlLabels:false`）。先异步渲染成
  cache、再由渲染期同步消费（分页量到真实高度，顺序反了就按源码高度排版、图一落地就溢出）。
  失败记 `render:mermaid` 诊断并保留源码，不留空白图框。
- **PDF 导出**：分页页壳 → 每页一张图 → A4 纵向，页数守恒（`addPage()` 从第 2 页起调）。
- **主题导出独立 CSS（P2-2）**：`themeToCss()` 输出可分享样式表。核心判据是
  **纯净页面复现主题**（渲染两棵树逐属性比 `getComputedStyle`），当场抓出 5 处映射缺失。
- **宿主接线判据**：`AsyncRenderWiring.test.tsx` 守画布/导出/设计器三条线；
  `PerfBudget` 抓出 mermaid 状态每渲染造新数组 = 每敲一键多触发一次重排。
- 测试环境预置引擎替身（`setCodeHighlighter`）——`vi.mock('@hertz/mdcore')` 拦不住
  workspace 源码包内部的调用。
- 设计理由见 [`D-229`](docs/archive/DECISIONS.md)，规则归属见 `docs/MD_STUDIO.md`。

### 修复：工程卫生——包内数据从未入库（26 条 pytest 红的长期根因）

- `.gitignore` 的裸 `data/` 匹配任意层级，`backend/monoline/data/icons.json` 与
  `data/reference/33-anti-ai-rules.md` 因此从未入库——新克隆里 26 条测试红而本机绿。
- 收紧为 `/data/*`，并对 33-anti-ai-rules.md 显式放行（产品自带清单，不是本机数据）。
  两个文件入库后 34 条测试全绿。

### 修复：图文工坊保存/删除 500（模型与迁移漂移）

- `LayoutRevision` 声明了 `updated_at`，而 `wave10_layout_data_safety` 手写建表 SQL
  没这列 → 每次 PUT/DELETE 都 500。测试拦不住：`hertz_test` 的 schema 由 `create_all`
  从**模型**重建，永远带着这列——只有走 alembic 的库才缺。
- 新增迁移 `wave34_layout_revisions_updated` 加列并回填；附带判据
  `test_revision_ids_fit_alembic_version_column`（超长 revision id 会让迁移最后一步回滚）。

### 完善：漂移看守（E1/E2）

- **结构漂移守卫（E1）**：新库 `alembic upgrade heads` → autogenerate 比对模型元数据，
  断言零 add/remove table/column——"模型加了列、迁移没加"此前在测试里永远绿
  （`hertz_test` 由 `create_all` 从模型重建，永远带着那列）。口径只报会在运行时炸 ORM
  的类别；成对变异：从迁移里删一列 → 测试红。
- **漂移检查 CLI（E2）**：`scripts/drift_check.py` 只打印结构漂移，把
  `modify_nullable` / JSON→JSONB / 索引差异等存量噪音降级为计数——真信号此前就是
  被这些噪音淹没的。退出码 0 无结构漂移 / 1 有。

### 完善：合规横幅（P0-1）+ 公式契约保真（P1-2）+ 稿件搜索（P1-4）

- **合规横幅**：mdcore 检测层（5 类 + 命理话术两层词表、拼音首字母别名、逃逸分隔符、
  代码块剥离且行号不变、白名单豁免）+ `CanvasPanel` 接线 + `ComplianceBanner.tsx`
  折叠横幅（词分组、行号跳转、忽略）。**无命中的正常稿横幅完全不出现**。忽略词入白名单
  随稿落库，刷新后仍豁免；忽略接线的成对变异判据守在宿主层。
- **公式契约保真进微信产物**：`data-mdcore-formula-tex` 不再被剥掉——它不是编辑器状态，
  是公式在平台产物里的数据契约（公众号清洗器剥 @font-face，验收要靠它认出公式、取回 TeX）；
  其余 `data-mdcore-*` 编辑器标记照旧剥。
- **稿件列表搜索**：按稿名过滤（大小写不敏感、Esc 清空），与选中态不互斥——过滤只是
  显示层，不换当前打开的稿。顺带修掉"点击已选中的稿行会把画布清空"这个真 bug。

> **未结**：用户报的"打开应用约一分钟后机器卡死"**未复现**（当前 dev 栈连续运行 CPU≈0%、
> 零自发重启；最可能是全量 pytest 与 dev 栈同时在跑，仍属推测）；Electron 37.10.3 有
> **36 条真实 CVE**，需独立改动面。


### 工程：dev.sh 的 reload 观察面收窄到 backend/

- `uvicorn --reload` 此前没有 `--reload-dir`，监听的是**当前工作目录整棵树**下的 `*.py`
  ——改 `tests/`、改 `alembic/` 都会把正在跑的应用重启一遍，而应用只 import `backend/`。
  现显式限定为 `--reload-dir backend`（实测：改 tests/ 不再重启，改 backend/ 照常重启）。
- 文档卫生收尾：`ROADMAP` 那 33 行会话记述移出（在飞状态归 `PROJECT.md`，其中量化的
  缺口升格进「已知缺口」表）；`AI_BASE.md` 补状态行（它是最久未更新的一份）。

## [v0.36.0] - 2026-10-15

**图文工坊（MD Studio）重做成排版工作台** —— 排版地基 2.0 + 中文语法 + 五轮真缺陷清算
（W1/W0/W2/W3/W4/W5）。本版的主线只有一句：**把"说支持、产物里却不成立"的东西逐条变成
产物里成立的东西**，并为这件事加上产物级门禁。

### 排版地基 2.0
- token 体系 5 → 36（墨色五层 / 主色族 / 字体 / em 节奏 / 形状 / 样式开关），主题只写差异项
- 装饰一律真元素（伪元素过不了微信清洗器）：章节编号、列表序号、三圆点、引用大引号全部渲染期物化
- 派生只有一处作者：`derivedSlots(tokens)` 永远跑，逐键叠在主题自带样式之上（此前"不改色就没槽位"，斑马纹/序号配色/代码头部静默消失）
- `accentInk` 用 WCAG 相对亮度算对比度再二选一；em 化字号与间距（改字号自动带着间距缩放）
- 9 套主题迁到新体系，各有可讲的性格（药丸/荧光/着重号/章节编号/四角框…），结构基座一处作者
- 新增 `scripts/typography-baseline.mjs`：每套主题一张产物层基准图，逐像素比对，verify.sh 第八步
- Phase 3 主题设计器（mdstudio 右栏抽屉）：35 个变量 / 10 个分区，改动即预览；派生变量（accentInk/soft/rule/hl）默认只读并可「固定」；自建主题存本机（localStorage）并支持 JSON 导入导出，自建 id 必须带 `user:` 前缀且不许撞内置名
- Phase 4 编辑器（CodeMirror 6）：行号 / Cmd+F 搜索面板 / 撤销重做 / Markdown 高亮 / 括号配对；大纲面板（1~3 级标题，点击跳行）；编辑器 ↔ 画布 双向联动（光标行高亮画布对应块、画布点段落选中源码段）；左栏拖拽分栏（240~640px，localStorage 记住，方向键可调）
- 排版基线样例补上行内/块级公式，并让基线页面注入 KaTeX CSS
- W3 排版深度：设计器新增「层级与组件尺寸」分区，8 个旋钮——标题层递（按级次累除，`1` = 原样、>1 更陡）、图注/引用/代码/表格的相对字号、代码行距、单元格内边距、列表项间距。这一层此前一个字都没有，"正文大一点、图注小一点"这种最常见的比例关系做不出来

### 中文语法与卡片能力
- Phase 2a 中文排版语法（新增 7 个依赖，全部实现在 IR 层）：`==荧光笔==`、`> [!NOTE/TIP/IMPORTANT/WARNING/CAUTION]` 提示块、`- [x]` 任务列表（→ ✅/⬜，微信整类剥掉 `<input>`）、`H~2~O` / `E=mc^2^` / `<ruby>` 注音、`:短码:` emoji、定义列表
- Phase 2b 内容件：`[toc]` 目录（收尾统一回填条目，锚点重名不撞车）、`#话题`、`[color:#xxx]文字[/color]` 受控彩色通道、`{70% left}` 图宽与对齐（宽度夹 10%~100%）
- 语法守卫（切片 1）：`parseToIRDetailed()` 给出未建模语法清单（类型/次数/行号），未建模 token 一律「保内容 + 记账」而不是静默丢弃；厨房水槽样例把未建模集合守成空集
- 守卫当场抓出并修掉三个真缺陷：**嵌套列表让其后整篇 token 错位**（第二个列表项退化成段落、任务列表 checkbox 丢失）、定义列表与脚注正文整段从成品消失、`paragraph_open` 用位置跳过（+3）而非按深度配平（流里多一个 token 就整段变空）
- 据此建模：定义列表（`deflist`，一个术语多条释义）与文末脚注区（`footnotes` + 可回跳上标角标），两者都进小红书文案
- 卡片页壳改五层（底纹 / 装饰 / 页眉 / 正文 / 页脚），只有正文层进测量流——卡片终于有底纹与装饰位；`---` 在卡片平台强制分页、在长文里仍是横线；顺带修掉「三套小红书主题都用 dots 横线样式，导致 `---` 的分页标记没被加上、强制分页静默失效」
- 小红书封面改成**独立一页**（角标 / 自适应字号标题 / 副标题 / 水印），正文页整体后移、页码从 1 重新起算；标题字号在测量台上二分"尽量大但放得下"，修掉「分页之后才把首页标题放大 1.5 倍，放大后装不下被 overflow:hidden 裁掉」的溢出/截断
- 卡片基线补一张**正文页**（原先只拍 pages[0]，封面独立成页之后它变成封面，正文页一次都没被拍到——分页错位在基线里全都看不见）
- 顺带修掉页壳层化丢掉的两处内联样式：页脚的左右分布（署名与页码贴在了一起）
- 小红书卡片比例五档（3:4 / 2:3 / 9:16 / 1:1 / 4:3），坐标系从历史遗留的 1242 切到 **1080 宽**（小红书官方与参考实现共同在用的导出宽）；比例/封面副标题/角标/页眉/页码开关全部存在 cover JSON 槽
- 画布改为**单页展示** + 翻页条 + 缩略图条（原先横向排一排卡片，每张 310px 宽、正文 30px 缩到约 7.5px，等于看不见也点不准）
- 小红书卡片**视觉身份**：五种可平铺底纹（方格纸/点阵纸/横线纸/细网格/牛皮纸）+ 三套贴边装饰（和纸胶带/备忘录状态栏/杂志细线），四套主题各配各的；全部内联 SVG 保证基线像素稳定；右栏可换

### 「说支持、产物里不成立」的清算（W1）
- 修掉「说支持、产物里不成立」的公式链路：KaTeX 样式表与 @font-face 此前**全仓无人引入**，公式在画布/导出/剪贴板三条路径上从来都是一堆没排版的字符；现在宿主入口引入 CSS，mdcore 侧补 CSS 缺失探测、渲染失败回落、平台适配器的 `data-mdcore-formula-tex` 显式契约（此前靠 class 认，回落形态没有 class，公式在平台产物里是空白）
- 导出闸门：`.katex` 存在时显式 load 12 个 KaTeX 字族（@font-face 懒触发，`fonts.ready` 会先返回，截图截到 fallback 字体字宽全错）；图片等待加 8s 超时（此前一张挂起的图能让导出永久转圈）
- 修掉表格链路的四件"说支持、产物里不成立"：`:---:` 对齐被整个丢弃（数值列恒左对齐）、窄表无横滚容器（单元格被压扁逐字折行）、圆角写在 `display:table` 上无效、单元格无断词策略；跨页续块改为克隆横滚容器而非 table
- 行内元素各归各槽：行内图片此前复用**块级** image 槽（含 `display:block; margin:0 auto`），段内插一张图整段被撑成块级、图文流断掉；行内图此前也不支持 `{60% left}`（记号写在 inline 层，字段却只加在块级上）；`[color:…]` 彩色文字、硬换行、列表项内容补上各自的槽；微信外链脚注的 12px/32px 字面量收口为相对字号（卡片正文 30px 时 12px 是"看不清"）
- 修掉代码块链路的三件"说支持、产物里不成立"：围栏 info 整串当语言用（` ```ts title="a.ts" ` 整块不高亮、标签显示整串）、Mac 三色点是 0×0（真浏览器里不可见，而测试只断言背景色把缺陷钉成了"正确"）、高亮配色只有 6 类（`print`/`SELECT`/`int` 全和普通文字一个样）——新增 `parse/lang.ts` 统一「归一化语言 + 可读标签」，配色扩到 40 类并由判据守成浅深两套键集相等；删掉解析期那份死的 `highlight` 回调（高亮的唯一作者是 apply 阶段）
- 死样式与死 token 清算：`shadow`/`border`/`inkSoft` 三个"声明了、主题也写了值、但没有任何槽读它"的 token 全部接到真实槽位（此前在设计器里拖滑杆毫无反应，比没这功能更伤信任）；`quoteL3` 从死槽变活槽（层级此前按子块下标算，三层引用与两层长得一模一样）；`figure`/`toc`/`figcaption`/`cardFooter` 的双份真相源合并；`SECTION_MARGIN` 死导出删除
- 渲染层诊断与解析层对称：`renderBlock` 的兜底此前 `return null` 静默吞块，现在记账 + 产出可见的退化段落；`applyTheme()` 可选收 diagnostics
- 诊断横幅：解析层与渲染层那两本"没支持"的账，从此在画布上看得见——可折叠、按 token 与源码行列出、同语法合并计数，正常稿件零噪声。内核侧把渲染账透传到 `paginate` 与 `xhsCards`（小红书卡片走 paginate，不透传等于那一侧是瞎的）
- 列表项里的块级内容不再消失：项内 ``` 代码块此前**整段从成品里消失**，嵌套列表/表格被压平成一行，而没有任何断言会红。列表项结构从 `InlineNode[][]` 改为 `{ inlines, blocks }`（项内两种内容可以同现），渲染与文案导出同步跟进
- 修一处切片 13 带进来的回归：列表项文字被写了两遍（长文页面凭空长 174px）。当时判据里「本该 1 个节点却出现 2 个」的信号被用"改松断言"处理掉了——**看到断言值变了，先问为什么**

### 尺���、版面与比例
- 小红书阅读尺度对齐参考仓：正文 30px → 36px、边距 72px → 96px、行高 1.55/1.6 → 1.75，每行中文字数 31 → 25。**病根在控件不在主题**：右栏字号下拉一直是手机档位 `14–18px`，小红书 1080 坐标系也照给，点一下正文就掉到 16px——控件没坏，档位的量纲错了。现在档位按坐标系分（手机 14–18 / 卡片 26–40）
- 卡片装得下：小红书卡片展示高度此前是**写死的比例**，不看窗口多高，9:16（1080×1920）一律按 749px 显示，窗口矮一点就把卡片下半截切掉——切掉的恰好是页脚与缩略图条。现在按可用高度自动适配（含缩略图条预留），触到下限 0.2 改为滚动并打上 `data-xhs-fitted`；留白按平台收窄（小红书 p-2，微信/知乎不动）
- 四件事一起收（人话四连）：①**标题**——`headInk` 对 h1..h6 是死 token（base 写死 `color: inherit`），标题恒与正文同色、层级塌陷、设计器「标题」色槽拖了没反应；②**页码**——从左下角改成 flex 行里 `margin-left: auto` 顶到右下角，署名过长自己省略而不把页码挤下去；③**比例溢出**——自动适配量错了元素（量的是画布挂载点=卡片自身高度），形成正反馈越缩越小、切比例必溢出，改为量画布滚动区；④**栏目配置缓存**——切平台只换主题不换 `overrides`，小红书的 36px 字号会跟着进知乎把标题撑成两行，改为配置与主题按栏目分别存取（存在 cover JSON 槽，刷新不丢），切回来还给你那份

### 性能（W0）
- 输入性能（W0 第一片）：一条输入路径上叠了三段解析（大纲 / 光标反查 / 画布），而光标那条挂在 `setState` 的 updater 里且依赖 `source_md` → 回调身份每键都换 → **每按一键整篇重排 + 重新分页**，150ms 防抖挡不住。改为全页唯一一份 IR（大纲/画布/光标反查/导出共用），两个回调依赖清空、最新值走 ref
- 预览路径补上图片预载闸门：分页量的是 `getBoundingClientRect()`，而**未加载的图片高度是 0**，于是那一页被塞得过满、图一加载内容就被推下去，卡片在用户眼前重排。导出路径早有这道闸门、预览没有，于是"预览里会动、导出却稳"。闸门抽成 `waitForImages()` 两处共用，带 2s 超时且只重排一次（`lastRemeasureKey` 守死循环）

### 数据安全（W2）
- W2 数据安全落地第一批：软删 + 回收站（`layouts.deleted_at`，删除前自动留版本快照）、版本历史（`layout_revisions` 表，每次更新/删除落一份**改之前**的整份快照）、文档级撤销/重做（只管非文字变更：主题/平台/字号/封面/比例，文字仍归 CodeMirror，否则两边都管会退两段）
- W2 数据安全补齐：回收站与版本历史**界面**（恢复 / 彻底删除二次确认 / 回到某一版）；自动保存加固——改动立刻写本地快照、**落库成功才清**、保存失败时快照留着（否则那段内容只剩内存，关窗口就没了）

### 排版深度（W3）/ 语法（W5）/ 交互（W4）
- W5 语法补齐两处：①`汉字{拼音|hàn zì}` 此前整段降级成文字——`convertInline` 里那条分支写的是 `case 'ruby'`，而令牌类型叫 `ruby_open`，**一处的字符之差**；`<ruby>` 手写标签一直能用，所以更没人发现。②`++插入++` 原样吐字面量且**没有任何诊断**（没装插件就没有令牌，无从记账），自写一条 20 行的行内规则补上，三条硬约束：必须成对、内容不含空白/换行、`+++` 不算
- W4 交互两处：①文档级撤销/重做有了键盘通道（`Cmd+Z` / `Cmd+Shift+Z`），但**按焦点作用域分**——焦点在任何文本编辑区（CodeMirror 与画布块编辑器）里都整组让出去，否则「按一次撤销退了两步」，其中一步还发生在看不见的地方；②画布块编辑器补上 `Esc` 取消与 `Cmd+Enter` 保存（此前只有两个小图标按钮，而用户点完画布段落时手还在键盘上）

### 工程与门禁
- 测试流程加固：门禁加互斥锁（两个门禁叠着跑会把内存打满冻机）、vitest 并发从"按核数"降到 4、`verify.sh --quick` 可跳过最重的排版基线

### 判据
- mdcore 102 → 366 条、前端 219 → 357 条、后端 796 条（`tests/test_layout.py` 25 条）
- 产物层：13 张排版基线逐像素比对（阈值 0.5%），本版重录 6 张
- 结构层看不见、只有产物层抓到的：data URL 图片被静默降级成文本 / 封面标题被缩成 2.55px / 30px 卡片上的中文着重号变成一排点 / 长文页面凭空多 20px（代码块双重缩小）

## [v0.35.0] - 2026-10-13

自 `v0.34.0` 起 **10 个提交**。这一版把「图文工坊」从"能排能导"推到"能在画布上改、能一次出一批"，并把它发出去。

**图文工坊 / MD Studio（顶级新模块）**
- 新增 `@hertz/mdcore` 纯 TS 排版内核（pnpm workspace 包）：markdown → LayoutIR → 主题 → 平台适配 → 导出，可在 node+jsdom 下测试
- 三平台适配：微信渲染态样式内联 + 清洗器对抗 + 外链转脚注 + 一键复制；小红书测量式分页（二分断点 / 跨页重复表头 / 中文避头尾）+ 3:4 卡片图组 ZIP + 自动封面 + 品牌页脚二维码位；知乎降级渲染（表格转图 / 公式转源码 / 有序列表转文本编号）
- 导出：snapdom 主 + modern-screenshot 兜底，就绪闸门（字体/图片/双 rAF/像素 checksum）、缩放降级、长图 ≤8192px 切片拼接
- 9 套内置主题（每平台各含真深色款）、色盘一键换色（主色派生整套）、微调随稿入库
- 后端新增 `layout` 域（`/api/layout` CRUD + docs/Studio 导入，wave33 迁移）；前端新增 `/mdstudio` 三栏工作站页与侧边导航项
- 设计文档：`docs/superpowers/specs/2026-10-13-mdcore-design.md`（含 §9-§10 真浏览器验收读数与限度）

**画布内编辑与批量出图（D-226）**
- **点段落改文本**：画布上点任意段落 → 中栏开出块编辑器带出该段 Markdown，保存时按 `token.map` 行区间回写 `source_md`；**不做 IR→markdown 反序列化**，Markdown 仍是唯一真相源（左栏源文、自动保存、导出三条路都不改道）
- **拖分页边界**：小红书每页底部一条可拖边界线，吸到最近段落下沿即写一条强制断点，随稿存 `cover.breaks`；语义是「至少在这里断」——手动调边界**永不裁内容**（首版量到的字数守恒不破），往下拖最多多出几页
- 渲染态顶层块暴露 `data-mdcore-block/-line` 供画布反查，这两个标记在微信/知乎清洗时被剥掉，剪贴板产物里不留编辑器状态
- **批量出图**：左栏「批量」勾选多篇 → 逐篇出图 → **打成一个 ZIP**（`序号-稿名/page-01.png`，条目名过 zip-slip 净化）；单篇失败记原因不掐断整批，空源文跳过不白跑截图，取消也把已出的打包交付
- 门禁：mdcore 102 条 vitest（+8）、前端 219 条（+9）、后端 796 条（0 改动）；成对变异再验三次（删强制边界 ⇒ 分页断言红；块编辑不回写 ⇒ 点段落那条红；拖边界不写回 ⇒ 拖边界那条红）

### 已知遗留
- **修既有缺陷：转写端点不再隐式下载模型**（D-227）。`/api/studio/transcribe` 在模型未就绪时曾调 `ensure_model()` 悄悄拉 148MB——产物级门禁实测首调 **68.3s 越过 60s 预算返回 000**（契约要求 200 或 502），二次 1.4s；现在就绪探测不过就立刻 502 并指向设置页的「下载转写模型」，下载入口收敛为一处。未就绪告警键与下载失败告警键分开（原先共用一个，下载成功一次会把「未就绪」提示一起复位）
- MD Studio 的四个导出按钮仍**没在真实 Electron 窗口里点过**（自动化浏览器只能证到"管线产出了合法字节"，证不到宿主剪贴板权限与另存为路径）
- 手动分页边界按 IR 块序号记：改了源文导致段落数变化后，旧边界可能落到别的段落上（重拖一次即可，严格对齐需行号重定位，本轮判不做）
- 小红书无官方直发接口，产品形态仍是"导出图组 + 复制文案"手动发
- 画布内联编辑的吸附手感属产物层，jsdom 只证到"写回了什么"

## [v0.34.0] - 2026-09-30

自 `v0.30.1` 起 **42 个提交**（`git rev-list --count v0.30.1..HEAD`，2026-09-30 于本发版提交之前量）。

**为什么这一版把原来的 `[v0.33.0]` 段一起吃掉**：v0.33.0 从未打 tag、从未 push、从未出过产物（发版准备提交 `4d4f050` 之后 main 上又叠了 16 个提交：A 筛选、C-code 供给片、B 看板后端+界面、第 8 条体检）。给一段**没有发布过**的提交单独占一个版本号，结果就是「CHANGELOG 说 0.33.0 交付了 X，而任何 0.33.0 的产物里都没有 X」——这正是本仓一路在防的那类缺陷（见 D-185 之后各轮「文档说交付了、产物里没有」的补丁条目）。下面各小节按原样保留，新增内容追加在「已知遗留」之前。

### 文稿成片融合域（monoline，D-205~D-211，执行域独立菜单 `/monoline`）

- 九阶段文稿转视频全链：大纲审阅（合并/拆分/ pin 图）→ Kokoro 本地配音 → 组装 → 分镜 → 字体子集化 → 合成 → HyperFrames 门禁/渲染/交付；`scripts/monoline_warmup.py` 冷启动验收
- 逐拍精修：改旁白（单拍重 TTS）、换 kind/版式/图标/槽位、拖拽重排（音频跟随）、单拍/全片换音色、换主题、单拍问模型、快捷键 j/k/1-9
- 交付物：分镜浏览器内预览、MP4 行内播放与下载、字幕 srt/vtt、封面；作业列表 poster 缩略图
- 资产链：图片/BGM/Logo 上传冻结、品牌默认外观、音色试听、AI 写稿（主题/语气/篇幅）
- 地基回哺：API 清单 228 操作双向比对、标题排版 owner、阶段输入指纹、httpx 本地直连（`trust_env=False`）+ 502/503 重试
- 打包：`hertz.spec` 收 TTS 链与 monoline 运行期数据，冻结包内真机验证通过

### 本地引擎入包（v0.31 B1/B3，D-200）

faster-whisper 与 ctranslate2 升为主依赖、删掉到不了的 `asr` 可选组、本地引擎进固化包，并修掉冻结入口缺 `multiprocessing.freeze_support()` 的进程风暴（此前每构造一次模型就把主脚本从头再跑一遍，45 秒内进程 1→7、观测到 138 个残留）。实测代价：`backend-dist` 153M→305M，dmg 189,948,623→245,200,985 字节（+52.7MiB / +29%）；产物内 `/api/studio/transcribe` HTTP 200——转写与翻译从此不再取决于用户机器上有没有装对东西。

### 质量片 S1–S6（v0.32，D-201…D-204）

alembic autogenerate 删表闸（两个 `remove_table` 漂移不可逆操作先亮牌）+ 其 PyInstaller hiddenimports 回归修复；工坊转写改走 `asr.transcribe_cues()` 单一权威出口并把繁体字符集从 63 字扩到 83 字（原集漏掉真实模型输出，纠偏从未触发）；无效索引声明清偿（`add_fk` 2→0、`add_index` 8→4、`remove_table` 恒 0）；产物级发布门禁 `release-check.sh`（源码门禁 → 重建固化包 → 产物门禁，任一非零即禁止打 tag）；仓库内 pytest 告警 8→6（余下 6 条均在依赖生成代码里）；文档真相与门禁卫生四项。

### 设置页保存回归（v0.32 S4.1，影响面最大的一条）

**自 v0.20 起设置页点「保存」提交的是空 `overrides`**——所有改动只活在内存里，页面却 toast「已保存」（`git blame` 指到拆分那一次）。改为草稿态 diff + 按类型强制转换，并补前端 7 项 + 仓库级 7 项守卫防复发。

### 本地模型落位（v0.32 S4 / S4c，D-203）

Whisper 与翻译模型搬进应用数据目录（`HERTZ_DATA_DIR/models/whisper`）+ 一键下载；`HF_HOME` 不再参与，隔离数据目录即等价空缓存。状态卡五态化，把「还没问到」和「依赖没装」分开显示（此前二者共用一个红色结论）；工坊不可用改按异常类型分派，502 带应用内出路而非裸 500。

### 空壳条目治理（v0.33）

起因是「下载一直 403」。实测根因不是 CDN，而是采集器兜底「不确定就算 video_raw」把 **2011 条 `media_url == source_url`**（把帖子页当媒体）的空壳放进了可操作队列，其中 1989 条连正文都没有；点下载就是抓被反爬拦截的页面，403 还会把整域冻进冷却、连带 2089 条真视频停摆。交付：`pipeline/quality.py` 作判据唯一作者 + 新增布尔 `is_invalid`（wave30）+ `counts()` 与列表共用 `operational_filters()` + 异常区「空壳」池 + `engine._pending` 不再白跑 + 常驻数据体检 `integrity`（六条不变量，只报不改）+ 存量回填脚本（干跑默认）。dev 库实测 discovered 4703→2666、failed 181→27、queued 5→0，rejected 371 / published 18 一条未动。

### 网络与门禁收口

「本地目标直连、外部目标跟随代理」这件事原先被写了 8 遍（4 处手写关掉环境代理、3 处各自发现系统代理、1 处新增权威），全部收进 `infrastructure/net.py`；配套仓库级守卫从「只禁旧形状」改成**正向棘轮**——删掉收口即红，且有成对变异证据。并代修并发工作流欠下的门禁红（2×F401 + 2×N812 + 一个因打桩位缺失而 AttributeError 的测试），零业务逻辑改动。

### Reddit 凭证状态可见（v0.33，D-190 四件套第三例）

未配 `client_id/secret` 时 `ensure_reddit_token()` 直接返回 None，v0.3.7 的签名直链兜底**从未启用**，而界面上没有任何地方说这件事——用户体感只是「下载偶尔 403」。补一条能力矩阵条目（`off` 带出路文案、`ok` 说明已配置）+ 显示名 + `GET /api/pipeline/reddit-auth/status`（`?probe=true` 才真取 token，避免设置页渲染就打 Reddit）。可选能力，不阻断预检：匿名通道本就能用。

评审抓出并一并修掉的三处：判据「id 与 secret 均非空」原先在采集器里还有第二份写法（不 `strip()`，空格尾巴会两边判定不一致）——现收成 `deps.reddit_credentials_configured()` 一个作者、采集器也消费它；`probe=true` 原先可能命中模块缓存返回一个过期 token 冒充「刚验过」——现强制重取；保存凭证后矩阵不刷新（新条目要等重启或手动重测才变绿）——现凭证改动触发重算。守卫也补了行为腿：只扫源码字面量的断言会被注释喂饱，现改成 monkeypatch 判据 helper 后断言端点跟着变。

### 未评分区三轴筛选（v0.34 A，`6172dde` + `fb735b2`）

用户要转情感垂类，第一件需要的不是新内容而是「从杂域里把情感浮出来」。实测分母：未评分活口 2659，情感类 747（28.1%，高质量档 252）。三条轴全部**服务端**筛（`limit 500 < 活口 2659`，客户端筛只能看见最新 500 条，一旦情感不在里面界面就会得出「没有情感内容」的假结论）：

- 主题轴名单作者 `category.THEME_SUBREDDITS`（情感块实测**恰好 17 个**子版，与简报名单双向零差异）；质量轴阈值作者 `quality.QUALITY_TIERS`（loose 100/0.80、standard 500/0.90、strict 1500/0.94）；正文轴用 `length(coalesce(selftext,''))`，两档互补且 `with + without == 分母`。
- **缺省值不当成低质量**：实测未评分活口里 **17.2% 的 `upvote_ratio` 是采集器缺省的 0**（不是「真的 0 赞」）。任何 `min_ratio > 0` 的档位都会把它们**静默排除**——「未知」和「不合格」是两个事实。处置是单列 `quality.QUALITY_UNFILLED` 一档（可选、可数），不是把数字混进低质量。
- `GET /api/pipeline/items/facets` 与列表共用同一份条件（`service_queries.axis_filters`），**`total` 与 `hit` 分开报**（把筛后当全量是本仓被坑过的形状）；未知 `theme`/`quality` 抛 `ValueError` 并列出可选值，映射 422——「名单没配」不能伪装成「今天没有情感内容」。
- 界面：`core/preReviewFilter.ts` 是「界面选择 → HTTP query」唯一构造点，默认三轴全「全部」（默认情感会让人以为数据变少了）；`usePipelineData.test.tsx` 钉住选了情感+标准档就真的发出 `theme=sentiment&quality=standard`。

### 情感文字供给链可判的那半（v0.34 C-code，`aa206c2`）

- 匿名 JSON 通道补 `raw_json=1` 并与 OAuth 通道共用 `_listing_params`（`raw_json=0` 时 Reddit 按自家渲染返回正文，`&#32;`/`&amp;` 直接进库）。守卫数的是字面量出现次数 == 1，两个通道各写一份就会一边补一边漏。
- `quality.reassess()` 成为**唯一能摘隔离标**的出口（`stamp` 的既有语义是只加不清）。三条保守规则：终态不动、`shell_reason` 仍成立不动、`error_class` 不是本模块的原因码就不清——隔离位上挂着别人的失败记录时，静默摘标等于替别人宣布「问题解决了」。
- **修掉一条长期误报**：体检第 3 条 `downloaded_without_file` 原先不排除 `is_invalid`，把 v0.33 刻意停进异常区的空壳天天报成「产物缺失」；它还写死 `limit(500)` 私有窗口，正是本文件 `SCAN_CAP` 注释记过的坑复发。改消费 `operational_filters()` + 接回 `SCAN_CAP`，dev 库体检 **2 红 → 1 红**。
- 新增体检第 7 条 `story_without_text`。如实记一条：**它在 dev 库是绿的**（`count=0`），也就是说它不是能抓住这次供给断裂的那条——真正在报这件事的是 `invalid_share 2196`。别把它当安全网夸。
- `scripts/backfill-selftext.py`：默认干跑、每请求 100 个 id、四类计数分明；**出网探针失败就退出且一个查询都不发**——「0 条候选」既可能是已回填完也可能是根本连不上，脚本拒绝替运维猜哪一种。代理一律走 `net.system_proxy` 单作者（旧写法按 URL 前缀只给匿名通道挂代理，结果是「配了凭证反而不走代理」）。

### 看板替换发布 tab（v0.34 B，`754ff2c` + `5469344` + `de89099`，D-213/D-214）

用户原话：每天要给自己设一个文字目标（像 to-do），而「队列和日历大概没什么实际作用，我要发的话直接就发了」。定档两条：全部手动发、两个视图都撤。

- **是替换不是新增**：实测流水线页原本就有 6 个内层 tab（唯一作者 `pipeline/shared.tsx` 的 `PIPELINE_TABS`）。在被抱怨「结构没用」的地方加第 7 个是反方向。发布 tab 的实质内容正是 `approved` / `published` 两张列表 = 看板的「待发布」「今日已发」，于是**搬过去**复用同一批卡片（`PublishCard`/`AuditCard`/`StageItemRow`），不产生第二套发布入口。tab 数 **6→6**，`board` 放第 2 位，默认页签改 `board`。
- 顶栏完成度用**真实已发数**（`已发 N / 捞入 M`），不是手勾 checkbox——手勾要新表新状态机，且「勾了」和「发出去了」是两件事，那数字会自我安慰。
- 数据形状：`daily_goal`（一天一行）+ `items.focus_date`/`focus_note`（wave31）。选日期不选 `is_today` 布尔：布尔要每天凌晨有人清零，那是第二个写入口；日期让「昨天捞的」自然掉出今日列，零后台作业。`focus_*` 有意不建索引（沿用 v0.32 S2「先量再决定」）。备注长在卡片上——用户说他后面要自己加工。
- **判据各归一个作者**：列的划分只在后端 `pipeline/board.py`（`counts` 是截断**前**的数，界面写「共 N 条」不能拿展示条数冒充）；「界面上的某一天 → HTTP query」只在 `core/boardWindow.ts`（半开区间 `[本地零点, 次日零点)`，含两端会把午夜那条数进两天）；ISO 归一化只在 `service_queries.utc_instant`（否则「SQL 筛了 A 区间、界面按 B 区间分列」）。
- **撤界面不撤字段**：`queue_phase`/`scheduled_at`、`auto_publish` 槽位、可编辑 `ScheduleField`（被发布器读成 biliup 原生 `--dtime` 定时上传）全部保留。已知后果写进 spec §4.4：撤掉「入队」按钮后，自动发布**在界面上再也喂不进数据**，要开无人值守得走 API/Telegram。
- 两处 spec 判据按证据作废（§4.4c）：前端 `queueView()` 不能删——运营看板 `DashboardPage` 是活读者，而它写的是 `queryFn: pipelineApi.queueView`（**不带括号**），我按 `queueView(` 搜所以漏了，是 `tsc` 抓到的；`GET /api/pipeline/calendar` 不删——它有在跑的行为测试且读的字段仍可写。顺带修一条既存坏链：`/queue` 深链一直指向 `?mode=queue`，而 reader 只认 `pipeline|monoline` ⇒ 书签进来是 Studio。
- **第 8 条体检 `focus_orphan` 前置纪律（D-214）**：spec 原文那条判据照抄会造出一条长期红的报警器——「上午捞进今日、下午拒掉/归档/发布」是日常操作，而这三条 transition 谁都不清 focus。所以先给「清」一个作者（`board_store.clear_focus` 接进那三处），再上判据；视图层另留兜底 `FOCUS_EXCLUDED_STATUSES`，报警器坏掉的那天界面也不假装今天还有活儿。
- 本仓**第一条 i18n 门禁**（`frontend/src/i18n/catalog.test.ts`）：中英叶子键集相等（当前 1404 = 1404）+ 退役键既不在目录也不被引用 + 看板要的键两边都在。实测既存两处漂移（`common.copyTitle` 只在中文、`common.custom` 只在英文）都是代码里真在用的键，切语言会露裸键名——**补齐而不是加例外**。负向那条带两条对照组（判据必须能抓到 `t('…')` 直用的键，否则「零命中」只是判据不可达），并如实写下盲区：拼出来的键与放在 `labelKey:` 映射表里的键它看不见。

### 设置 ·「我的规范与固定计划」（v0.34，D-215）

用户要的是一条自己的产线：他已有大概规范与固定计划，需要一个**自己能编辑、布局清楚**的地方放着。

- 设置页导航新增一节（第 3 位，紧跟「AI 服务」）：**大概规范**与**固定计划**两个长文本 + 一个保存按钮，落 `runtime.yaml`（无新表、无迁移）。字段 `creator_norms` / `standing_plan`。
- **不并进 `channel_persona`，也不注入任何 prompt**：那个字段会被 `ai/router.py` 拼进脚本与标题提示词，合成就变成「我改一句自己的备注，视频口播跟着变」——用户要的是册子，不是又一个生效配置。页面上第一行就写明这件事，并把「要调调性请去 AI 服务」指路出去。
- **不放看板**：看板上那个是**每天一条**的目标（存 `daily_goal`），这两段是**长期一份**。按天的东西塞进设置页，每天要多切一次屏。
- 这条链由 v0.32 那套仓库级护栏自动兜住（`tests/test_settings_wiring.py`：能编辑的键必须有草稿、草稿必须在后端白名单里、`save()` 不许退回空载荷）——那正是 v0.20 起设置页「只演出不落盘」十几版的解毒剂。本轮新增 3 条测试（两条接线 + 一条真 PATCH→GET 往返，内容带中文与换行）。

### 开发入口修复：`webui.sh` 端口清理（v0.34）

`./webui.sh` 起不来：脚本打印「Port 8787 in use — stopping...」却什么都没停下来，新后端随后 `bind` 失败（`[Errno 48] Address already in use`）、整个进程组连坐退出；而用户查 3000 是空的（方向对，端口错）。两个独立缺陷：

- **SIGTERM 杀不动卡死的 uvicorn**：它接住信号走优雅退出，而优雅退出要事件循环还能转。改成 TERM → 轮询 → SIGKILL → 复查，仍占着就打印 pid 并**退出脚本**（不再让后端无声崩掉拖着前端一起死）；父进程只在同命令族（uvicorn/vite/pnpm）时才连带强杀，**用户的 shell 绝不碰**。
- **`lsof -ti tcp:$PORT` 连客户端一起返回**：实测造一个监听者 + 一个已连接客户端，不加限制时返回 3 个 pid——也就是浏览器开着 dev 页面时脚本会去 kill 浏览器。加 `-sTCP:LISTEN` 后只返回监听者。这个危险在改之前就存在。
- 验证用真复现体（`signal(SIGTERM, SIG_IGN)` 的监听者，确认 `kill -TERM` 后仍 LISTEN）：新 `free_port` 强杀成功、`FREE_RC=0`、已连接的客户端进程存活；空端口直接返回 0。

### 看板归位：搬到顶级菜单那一页（v0.34，D-216 覆盖 D-213 的位置那半）

用户看到实现后纠正：「我说的看板是放在顶级 menu 栏里，也就是进入软件默认的看板页面中，而不是流水线本身的子 menu 里」。顶级导航第 1 项本来就叫「看板」（`/dashboard`，且没有 `/` 路由时默认兜到它）——**我把他嘴里的「看板」当成了要新建的东西，其实那是个已存在的界面**。

- `BoardTab` 移到 `pages/dashboard/`，挂在 `/dashboard` 第一屏；原本那套只读评估面板（趋势 / 失败 / 成本 / 队列产能 / 频道洞察）**下移保留**，中间加一条「运营面板」分区标题——两块共用一页但不是一件事，没被点名删的东西不顺手清掉。
- 流水线子 tab **6→5**（`run / workshop / preReview / inReview / exceptions`），默认落「预处理」。发布入口跟着看板走，复用的还是同一批 `PublishCard`，所以依旧只有一套发布入口。
- 两个连带改动：① `preStage` 从 `PipelineView` 的 local state 搬进 `stores/execution`，动线要改的四件事（两轴 + 分段 + tab）抽成 `core/boardWindow.goUnscoredPatch()`——跨页了才暴露出「分段留在壳里就设不到」，上一版那根半根线（跳过去落在「已下载未加工」、筛选条不渲染）从此有了守卫；② `BoardTab` 的 props 从整包 `PipelineViewProps` 收窄成 `Pick<ReturnType<typeof usePipelineExecution>, …>`：不在主壳里就拿不到那些字段，为过类型编假值比声明真实需求糟。
- 这不算「加东西」，§4.4b 的「同级项不许上升」没被推翻：顶级页从「只读统计」变成「能干活的今天」，流水线一侧是净减一项。

### 看板重设计：三栏目 + 目标与待办合成一块（v0.34，D-217 覆盖 D-216 的界面形状那半）

用户第二次纠正，两条：「优化一下布局，看板分子 menu，现在模块有些多，其实可以合并一些功能到一起，比如今日待办和每日目标……发挥一些创造性把它放一起」；看到我先把目标与待办做成「一块里的两栏」后立刻否掉——「这个每日目标还有今日代办实际上是一个东西啊，你不要给我做成两个东西啊，你这个把简单东西搞复杂了。另外这个看板只是显示了，他不做设置。那么设置每日目标的地方在那个顶级 menu 的设置里面……你单独给他做一个子 menu 出来」。

- **一屏 16 个模块 → 8 个**，按 `今天 1 / 供给 3 / 成本与健康 4` 分栏目（既有 `TabBar` + `?tab=` 深链）。合并四处：趋势 + 漏斗水位 → 「供给水位」；原「发布 tab」那两列 + 队列 → 「待处理」；发布通道 + 自动产能 + 队列深度 → 「发布健康」；AI 用量 + 成本估算 → 一张卡两种看法。
- **目标就是那块标题**，不是另一张卡：标题=当日目标文本（只读）、右上一个数=完成度、正文=今日条目、底部一条 chip 带=今日已发。查询键九个全部逐字沿用（`pipeline-counts` / `pipeline-trends` / `pipeline-board` / `pipeline-status` / `publish-queue` / `channel-insight` / `pipeline-failures` / `ai-trace-summary` / `config`），同键同缓存——拆栏目不多开一路轮询。
- **每日目标的编辑搬进顶级「设置 → 每日目标」新子菜单**（`pages/settings/sections/GoalSection.tsx`）。它不并进设置页那份 runtime.yaml 大草稿：目标是按天一行存 PG，混进去会让一次无关的「保存设置」连带写回，而且挂着页面跨天后草稿仍拿着昨天的日期去保存。看板上的出路两条：「去设置里写」与「上次保存 …」。
- **撤视图不撤能力**：待审 / 待发布压成供给栏一张卡，但每条仍挂得动 `AuditCard` / `PublishCard`——它们是界面上唯一的单条过审与发布入口，压成文字清单就等于 approved 条目再也发不出去。卡片分派收成 `dashboard/shared.tsx::ItemCard` 一处（两栏共用），`focus` 的写点收成主壳一个 mutation。
- 顺手收成单作者的一处：设置分区清单从前有三份字面量副本（左栏导航、`?section=` 白名单、⌘K 面板），已漂过一次（D-215 的 `norms` 进了导航没进面板）。三份合成 `SettingsNav.SETTINGS_SECTIONS`，守卫 `pages/settings/sections.test.ts`。
- `BoardTab.tsx` 与其测试文件删除；`console.boardGoal*` 里编辑用的那些键退役（同义文案在 `settings.goal*` 重开），`console.boardColInWork` 与 `dashboard.funnel|usage|cost|monitorTitle` 随合并退役。

### 看板收成两栏 + 目标变成「一行一条待办，点了就勾」（v0.34，D-218 覆盖 D-217 的栏目划分）

用户第三次纠正，三条：「供给这部分的待处理不要有，没必要放这里」；「把今天和供给合在一起作为看板的默认页面，成本与健康就作为一个独立的子 menu」；「我们每次输入一行内容呢就代表着一个待办事项，所以渲染格式也需要给我优化一下，并且我每天能设置是否完成——点击一下我就完成了」。

- 栏目 **3 → 2**：今天（默认，含目标清单 + 今日条目 + 今日已发 + 供给水位 + 频道洞察）｜成本与健康。
- **一行 = 一条待办**：目标文本按行渲染成可勾选清单，点一下写回 `- [x] 那条`；主完成度改成 `待办已完成 x / y`，「已发 / 捞入」降为副行。不加列、不加迁移——勾选活在文本里，复制出去仍是一份能读的清单，换一天就是新的一行。判据唯一作者 `core/goalChecklist.ts`：未标记的行也是待办（不该为了用勾选先学会写语法）、只改被点那一行且**保留换行风格**（全文 CRLF 点一次勾不该把整段重排）、取消勾选留 `- [ ]`。
- 看板仍**不编辑目标文字**（textarea 只在「设置 → 每日目标」），只是多了勾选这一件事。
- **「撤视图不撤能力」这条救回一个洞**：实测 `approved` 条目自 D-213 起在整个界面里只剩看板「待发布」那一列一个落点（流水线里 `stageApproved` 只做批量选择反查，界面上也没有批处理发布按钮）。直接删那两列就等于让已过审的条目再也发不出去，所以入口搬去流水线：**审核页新增次级分段「已过审待发」**（复用同一张 `PublishCard`）+ **`TodayPick`「捞入今日」**挂到预处理 / 待审 / 已过审待发三个列表的每一行。`focus` 写点收成 `usePipelineActions.setFocus` 一处，失效同时覆盖看板那份缓存与流水线的阶段/计数。
- 待发那一段**不给**待审的搜索/低分/随机/排序控件（那些 state 只作用在待审列表上，画上就是「看着能筛、实际没发参数」的 UI 谎言）；分段计数用后端 `counts`（截断前）。
- 退役六个键，其中 `console.publishHint`（「经『运行 → publish』批处理发布」）在界面上根本没有对应路径——一句假话跟着那两列一起走。

### 今日待办做成右侧悬浮，默认页只剩供给水位（v0.34，D-219 覆盖 D-218 的今天页形状）

用户第四次纠正：「悬浮栏的形式把这个今日待办这部分做成一个悬浮的吧……放在看板右侧」；「看板默认的话只有一个供给水位，一个趋势图」；「『今天还没有捞入任何条目』这个功能给它去掉，只写一个今日已发……有一个最简单的指标就可以了；原来今日待办下面这两个部分删掉，就保留上面的部分」。

- 今天页 = 主区**只有供给水位**（趋势 + 漏斗 + 频道洞察），右侧一块 `lg:sticky lg:w-80` 的**悬浮「今日待办」**：哪一天 + 目标清单（一行一条、点了打勾）+ `待办已完成 x/y` + 一个最简指标 `今日已发 N` + 出路两处（改文字 / 上次保存）。
- 条目列表与今日已发那排 chip 从看板上删掉；`core/boardWindow.goUnscoredPatch()` 跟着删——那条跨页动线（设两轴 + 切分段 + 换 tab）唯一的消费者就是被删掉的空态按钮，留着就是留一份没人调用的形状。`boardActions.ts` 一并删除，看板页不再挂流水线那包动作。
- **补录播放/互动数据的入口差点被一起删掉**：它以前只活在那排 chip 上（流水线里从没渲染过已发布列表）。分母实测 `published` 19 条里 **12 条录过 stats**，是他真在做的事，所以按同一原则搬而不删——**审核页第三个次级分段「已发布」**（每行 `数据` + `打回审核`，计数用后端 `counts`）。三段现在是 待审｜已过审待发｜已发布。
- `focus_note`（加工备注）这次确实没有界面写点了（输入框长在被删的条目行上）。实测 dev 库 **0/5281 用过**，字段与 `PATCH /focus` 全留（撤界面不撤字段），但如实记一句：**现在界面上喂不进加工备注**。

### 待办变成长期一份，勾选按天重来（v0.34，D-220 改的是读侧语义，表结构未动）

用户第五次纠正：「这个待办实际上我不需要每天都设置它，基本上是一段时间或者很长一段时间我才需要修改一次……每天它实际上是类似相同的东西，所以每次保存就几乎等于永久保存，也就是说每天都是这个任务」。这否掉了「一天一行 = 每天重写一份」的隐含假设。

- **改读不改存**：`daily_goal` 仍是一天一行，但那天没有行时**沿用最近一份**（`goal_date <= 那天`），并回一个 `carried_from`；`/board` 报 `goal_carried_from`。`goal_date` 回的仍是被问的那天——回源日期会让界面以为今天已有行，第一次保存就写到别的日期上去。
- **昨天的勾不算今天的完成**：沿用那一刻把每个 `- [x]` 洗成 `- [ ]`（新增 `core/goalChecklist.clearGoalTicks`）。洗勾只在界面做——后端只回答"抄哪一份"，一行怎么算勾着的判据仍只有一个作者。
- 第一次点勾 = 建出今天那一行（给今天拍快照）；历史那天有自己的行就按它自己的勾显示，日期拨回去还看得到当天做了什么。**未来的行不往前抄**（今天不该显示明天打算做的事）。
- **不加表不加列**：换成「一份长期清单 + 按天勾选表」需要行身份对账——删一行或重排一次，勾就指错行，那才是真正的第二真相源。
- 设置那一节改名「待办清单（长期一份）」，说明改成「没写过的那天会自动沿用最近这一份，勾选每天重新来」；悬浮栏小字在沿用时显示「沿自 10 月 3 日」而不是一个昨天的「上次保存」。

### 一行里的「目标 + tag」：第一个字段是目标，后面空格隔开的是 tag（v0.34，D-221；纯前端解析，存储未动）

用户：「我每一行的文字会用一个空格隔开，保存到看板之后渲染时在右侧渲染对应的 tag——我的第一个字段是我的目标，后面用空格隔开的字段都是 tag」。

- `core/goalChecklist.ts::parseGoalLines` 多产出 `title`（第一个字段）与 `tags`（之后每个空格隔开的字段），悬浮待办每行右侧把它们画成小 chip；连续空格/制表符不产生空 tag，没有后续字段的行不生 chip。
- **文本仍是唯一真相**：没加 tag 字段、没加表、没动端点。`- [x] 改开头 AITA 高质量` 复制出去还是那份清单；点勾只换标记，**tag 一个都不会丢**（有测试钉住）。
- 代价如实写在代码和设置说明里：目标短语自己不能带空格——「过一遍 AITA 前 20 条」会被读成 目标=「过一遍」+ 三个 tag。想改成语法化的 `#tag`（目标可以是整句）只需改 `splitTitleTags` 一个函数，界面与其余测试不动。

### 评分器不再对着空气打内容分（v0.34，D-222）

调研「自动评测要不要引入」时查出来的缺陷：`ScoreStep` 传给评分模型的 `content` 是硬拼的两行 `subreddit: …\nscore: …`，而 prompt 把它标成「内容：」——**八维里的 `completion`（有没有头有尾）与 `emotion`（情绪价值）一直在给"标题 + reddit 热度"打内容分**，而 `score_reasons` 里没有任何一句话说明这件事。实测背景：库里 `selftext` 非空 0 / 5,281。

- 新增 `score_input(item) -> (content, basis)`：正文够长（阈值仍归 `quality.MIN_STORY_CHARS`，不复制数字）才送进请求并记 `basis="body"`；没正文照实记 `title_only`，不猜也不造一段看起来像内容的上下文。
- `basis` 由**服务端**写进 `score_dimensions`（模型没有渠道知道我们喂了什么，不采信自报），并追加一条理由；规则引擎那条路也标同一个字段——不能只有 LLM 路说实话。`ScoreDims` 只渲染数值维度，所以新字段不会把卡片画脏。
- 新增 `SCORE_BODY_CHARS = 2400`：正文按字符先截一次，让"评一次花多少 token"由这一步决定，不受超长帖摆布。
- **这条修的是"谎称"，不是"分数准不准"**：存量条目要等 C-run 回填正文后重跑评分才会有 `basis="body"` 的分。

### v0.34 的验证账（数字由命令产生，不心算）

- 源码门禁 `./scripts/verify.sh` 五段全绿多次；于设置节那块之后的一次：**ruff 0、全量 pytest 587 passed、tsc 0、vitest 17 文件 77 tests、vite build OK**。基线从 v0.33 准备时的 521 涨到 587（A +25、C-code +16、B 后端与界面 +22、设置节 +3、dev.sh 与 i18n 门禁带来的增减另计）。
- **看板重设计（D-217）之后的一次，2026-10-04**：`./scripts/verify.sh` 五段全绿——ruff 0、**pytest 587 passed**、tsc 0、**vitest 20 文件 / 94 tests**、vite build OK（1,188.20 kB 入口块，与改前同量级）。测试增减：`BoardTab.test.tsx`（5 条）拆成 `TodayPanel.test.tsx`（6）+ `SupplyPanel.test.tsx`（4）+ `sections/GoalSection.test.tsx`（4），另加 `settings/sections.test.ts`（3）与 i18n 那条「每个叶子值必须是字符串」。
- 重设计这轮的浏览器验证是在**他正在跑的那台实例**上做的（vite :3000 + `--reload` 后端 :8787，同一份工作树，所以验的就是被改的代码），并**回读库**：供给栏「捞入今日」⇒ `items.focus_date='2026-10-04'` 且今日栏 0/1；「移出今日」⇒ 回 0/0 且全表 `focus_date` 零行；设置里写目标 ⇒ `daily_goal` 落盘带 `updated_at`，看板标题显示那段字（只读），点「上次保存」跳 `/config?section=goal` 且 textarea 就是那段；三个栏目 innerText 里没有任何裸 i18n 键名。探针目标行已删回原状（`DELETE 1` ⇒ `daily_goal` 0 行）。
- **D-218（两栏 + 勾选清单）之后的一次，2026-10-04**：`./scripts/verify.sh` 五段全绿——ruff 0、**pytest 587 passed**（后端零改动：勾选复用既有 `PUT /goal/{day}`）、tsc 0、**vitest 22 文件 / 107 tests**、vite build OK。测试增减：`core/goalChecklist.test.ts`（8 条，含「只改被点那一行」与 CRLF 保真）、`hooks/usePipelineActions.test.tsx`（2 条：`setFocus` 把 PATCH 原样发出 + 三份缓存一起失效，并带一条「它没失效的那个键确实不在清单里」的对照组）、`TodayPanel.test.tsx`（9 条，含顶到 4000 字上限时不发请求）、`SupplySection.test.tsx`（3 条）。
- D-218 的浏览器验证同样在**他那台 `--reload` 实例**上做并回读库：设置写三行 ⇒ 看板渲染 3 个勾选框（空行不算一条）；点第二条 ⇒ 界面 `0/3 → 1/3`，库里 `goal_text` **只有那一行**前缀变成 `- [x] `，另两行一字未动；审核页「已过审待发 (2)」出 `PublishCard` 与捞入今日 ⇒ `focus_date` 落库、按钮变「已在今日」置灰 ⇒ 回看板今日列真有它 ⇒ 点移出 ⇒ 库里 `focus_date` 全表 0 行；预处理列表 2 行 2 个捞入按钮。探针目标行已 `DELETE` 回原状（`daily_goal` 0 行）。
- **D-219（悬浮待办 + 只剩供给水位）之后的一次，2026-10-04**：`./scripts/verify.sh` 五段全绿——ruff 0、**pytest 587 passed**（后端仍零改动）、tsc 0、**vitest 22 文件 / 106 tests**、vite build OK。`TodayPanel.test.tsx` 判据换了：勾选往返、超长拒发、无 textarea、指标读后端 `progress`、**条目卡与空态动线一条都不渲染**（`data-testid` 计数为 0，并配一条「整段文本确实渲染了」的对照组，防组件没挂也测成 0）。
- D-219 的浏览器验证：写三行目标 ⇒ 悬浮栏 3 个勾选框 ⇒ 点第三条 ⇒ 界面 `0/3 → 1/3` 且库里**只有那一行**变成 `- [x] 只筛不发做复盘`；DOM 结构量到主区第一个子元素 `flex-1`（里面只有「供给水位」那张卡，趋势 svg 在其中）、第二个是 `ASIDE.lg:sticky.lg:w-80`（标题「今日待办」）；流水线审核页三段 **待审 0｜已过审待发 2｜已发布 19**，已发布每行有「数据」与「打回审核」。**悬浮的几何未验**：该页 `window.innerWidth=0`、`visibilityState=hidden`，`getBoundingClientRect()` 报 0×0，吸顶位移与宽度读不到有效值，观感与滚动行为留给用户在真窗口确认。探针目标行已 `DELETE` 回原状（`daily_goal` 0 行、`focus_date` 全表 0 行）。
- **D-220（长期一份 + 勾选按天重来）之后的一次，2026-10-04**：`./scripts/verify.sh` 五段全绿——ruff 0、**pytest 590 passed**（587 + 3 条新腿：沿用最近一份 / 未来的行不往前抄 / `/goal` 与 `/board` 都报 `carried_from`）、tsc 0、**vitest 22 文件 / 111 tests**（新增洗勾幂等、CRLF 保真、"沿用那天不算改过"）、build OK。两条旧判据按新模型改了形状并留痕：`test_goal_put_then_read_back_through_http` 从前断言「换一天读回空文本」（钉的正是被否掉的模型），现在钉「沿用 + 不建行」；`test_get_goal_is_side_effect_free` 把日期挪到 1999 年——测试库共享，任何更早存在的行都会让「什么都没有」的前提不成立。
- D-220 的浏览器验证：中途他本机 `:8787` 卡死一次（`/api/health` 25s 零字节，本会话第二次同一形状），我从同一工作树起的对照实例 `:8899` 立刻 200，据此判定卡的是那个进程而不是这批代码（没有动他的进程）。恢复后在 `:3000` 走完并回读库：10-01 那份带勾清单 ⇒ 今天显示 **3 个未勾 + 「沿自 2026-10-01」**；点第一条 ⇒ `1/3`、小字换成「上次保存」、库里新建出 `2026-10-04` 那一行且只有第一条带 `- [x]`（10-01 原样未动）；日期拨回 10-01 ⇒ 显示它自己的勾。探针两行已 `DELETE` 回原状（`daily_goal` 0 行）。另记一条环境事实：后端 CORS 只放行 `settings.frontend_port` 那一个源，自起的第二份前端（:3001）连 :8899 会全部 `Failed to fetch`，UI 验证只能用 :3000 + :8787 这一对。
- **D-222（评分输入）之后的一次，2026-10-04**：`./scripts/verify.sh` 五段全绿——ruff 0、**pytest 596 passed**（590 + 6：`score_input` 三条纯函数腿 + 步骤三条腿，含"没正文不许画『正文：』这一栏"和"规则引擎也标同一个 basis"）、tsc 0、vitest 22 文件 115 tests（本轮前端零改动）、build OK。他本机 :8787 在 `--reload` 吃进这次改动后仍 200（`/api/health` 与 `/api/pipeline/items` 各一次），说明新模块图能加载。**未做真实 LLM 调用验证**：跑一次要花钱且会改写他一条存量条目的分数，故停在"送进去的 payload 里真有正文"这一层断言。
- **D-221（一行里的目标 + tag）之后的一次，2026-10-04**：`./scripts/verify.sh` 五段全绿——ruff 0、**pytest 590 passed**（本轮后端零改动）、tsc 0、**vitest 22 文件 / 115 tests**（+4：目标/tag 拆分、连续空格不生空 tag、点勾不许吞 tag、渲染出 chip 且不生空 chip）、build OK。浏览器在 :3000 写三行带 tag 的清单 ⇒ 悬浮栏逐行显示「改开头」+ chip「AITA」「高质量」，「只筛不发」那行没有 chip；点第一条 ⇒ 勾上且 chip 一个没丢，库里写成 `- [x] 改开头 AITA 高质量`、其余两行原样。探针行已 `DELETE` 回原状（`daily_goal` 0 行）。
- 变异证据（每条新判据都验过「摘掉能力本身」会红）：窗口改成两端闭、`counts` 改用截断后长度、`focus_date` 参数收下不用、端点少传 `limit`、三处 `clear_focus` 调用任摘其一、第 8 条从 `CHECKS` 删除、回填脚本摘掉探针或把代理改回按前缀分支——各自把对应测试跑红。
- 迁移 `wave31_board_goal` 在一次性真库 `hertz_wave31_probe` 上跑完整往返（`upgrade heads` ⇒ `downgrade -1` ⇒ 再 `upgrade`）后 `dropdb`；heads 迁移前后**都是 2**（悬空分支 `wave21_glossary_remove` 按定档不动，有测试钉住）。
- 界面在浏览器里真用过（vite :3000 + 自建 :8899 后端 + dev 库）：看板是默认页签、五列真数据、目标保存后**换页回读仍在库里**、捞入今日 ⇒ 列 0→1 且「捞入 1」、备注失焦落库、移出回到 0、空态动线落在未评分且三轴为情感+有正文。探针数据已清干净（`daily_goal` 0 行、`focus_*` 非空 0 行，清空走 PATCH 而不是手改库）。**截图与观感未验**（browser-use 拿不到可见面，指针/视觉动作被拒），验的是结构、文本与真写库回读。
- 设置那一节：**没在他正在跑的实例上点保存**——`save()` 提交的是整份草稿差集，往里写示例文字有覆盖他现有配置的风险。浏览器侧只验到渲染（导航第 3 项、两个 textarea 的 rows/占位文案、未编辑时保存按钮 disabled），落盘与回读由 pytest 那条真 `PATCH /api/config` → `GET` 往返覆盖。他此刻的 `runtime.yaml` 里这两段仍是空串。



1. **141MB Whisper 模型的全量冷启动首下未实测**：本机代理 egress 多次整体中断，只拿到 30MB/141MB 进度与完整失败路径证据。判据已沉淀为 `scripts/sim-newmachine.sh --with-download`（断言模型落进应用目录且 `~/.cache/huggingface` 一个字节不长）。
2. **Reddit 签名直链兜底仍未闭合**：`pipeline_reddit_client_id/secret` 为空时 `ensure_reddit_token()` 直接返回 None，v0.3.7 的兜底从未启用。本版只做到「这件事可见」（能力矩阵 `reddit_auth` 条目 + `GET /api/pipeline/reddit-auth/status`，probe 需显式 `?probe=true`）；闭合需要用户去 `reddit.com/prefs/apps` 建 script 应用后填凭证。
3. **情感文字供给链只修了一半**：`items.selftext` 在 dev 库 5281 行里 0 行非空，隔离的 2196 条中 2013 条落在情感名单、1982 条来自文字为主子版，未隔离的同子版只剩 6 条。本版落的是**可判的那半**（C-code：`raw_json` 单作者、`quality.reassess()` 唯一清标出口、体检第 7 条、回填脚本）；**C-run（真回填那 1982 条）仍未执行**——它需要出网，而 2026-09-30 复测把原因定准了：代理与出网本身是好的（`pypi.org`、`github.com` 直连与经 `127.0.0.1:7897` 都是 200），**是到 reddit 的通路被单独挡住**——`www` / `oauth` / `api` / `v.redd.it` 四个域名各测两遍全部 `000`，`1.1.1.1` 的 DoH 也超时（拿不到干净对照），而本机解析 `www.reddit.com` 只回 `ipv6_address: 2001::1`（注入特征）、无 A 记录、`/etc/hosts` 没写死。所以这台机器不修好代理规则/DNS，采集与回填都跑不动——与代码无关。命令已就绪：`uv run python scripts/backfill-selftext.py`（先看干跑，再 `--apply`）。也就是说**装好这一版之后，情感「文字」垂类的可操作弹药仍然是 6 条而不是 1982 条**，别把 C-code 当成供给恢复本身。
4. **测试替身会永久遮蔽配置代理（本片修 I3 时发现，未修）**：`monkeypatch.setattr(settings, …)` 撤销时把旧值写成 `_EffectiveSettings` 的**实例属性**，从此遮蔽对 `runtime.yaml` 的 read-through——同一进程内后续测试看到的不再是真配置。本次在测试内局部规避并写明，真正的修法在 `backend/config.py` 的代理形状，留作 v0.34 独立切片。

5. **本条版本号对应的产物尚未生成、也未发布**：`[v0.34.0]` 这一段写的是「代码已在 main、源码门禁全绿」，**`scripts/release-check.sh`（产物级门禁）未跑，tag `v0.34.0` 未打，`origin/main` 落后 16 个提交**。三者都需要单独授权后才动；在那之前任何「v0.34.0 已交付」的说法只适用于源码树，不适用于任何可安装的产物。
6. **看板那三处「界面写点已撤」是决定而不是遗漏**：撤掉「入队」按钮与队列/日历视图后，`auto_publish_tick` 在界面上再也喂不进数据（它的筛选条件是 `queue_phase == 'ready'`）。代码、端点（`POST /items/{id}/queue`、`GET /publish/queue`、批量入队）与产能槽位一律保留，要开无人值守发布得走 API 或 Telegram 侧写相位。
7. **评分器与结果的关系仍未验证（D-222 只修了"输入不诚实"这一半）**：唯一可用的对照是 10 条「有分数且有播放」的已发布条目，Spearman **−0.43**（分最高的 8.07 只有 6 播放）——样本太小，只能算提示，不能证明评分无效。要真回答"分数准不准"需要两步：① C-run 回填正文后重跑评分；② 把"你拒掉的"按原因切干净（实测分数 ≥7 被拒的 273 条 **100% 带 `error_class`**，那是供给坏了不是你觉得不好），再算 分数→通过/拒绝一致率 与 分数→播放秩相关。落点建议 `scripts/eval-score.py`（默认干跑、打印分母、不做 CI 红绿）。


## [v0.30.1] - 2026-09-23
### 补丁发布：三处「文档说交付了、产物里没有」的缺陷

- **修复脚本工坊转写端点从未可用**：`POST /api/studio/transcribe` 在函数内 import 了 `asr` 模块并不存在的 `whisper_importable`（真符号是 `whisper_available`），且该 import 在 try 之外——任何真实请求以裸 ImportError 崩成 500。因是函数级 import，ruff / tsc / 全部后端测试都看不见
- **修复新克隆冷启动即挂**：`scripts/dev.sh` 与重构计划书里的初始化指令仍用单数 `alembic upgrade head`，在多 head 现状下被 alembic 直接拒绝（`webui.sh` 是这两个的入口）；`DECISIONS` 里 D-184 的历史记述按原样保留
- **修复外部 PostgreSQL 逃生通道**：固化后端建库时手拼 DSN 丢掉口令，导致「设 `HERTZ_DATABASE_URL` 指向外部 PostgreSQL」这条被明确推荐的路径在迁移之前就因认证失败死掉；内嵌 PG（trust 认证）行为逐字节不变
- **修复随挂钟变红的发布闸门**：排期重排测试把「当天窗口排满 → 保持无排期」这条正确行为判成失败，本地约 20:00 之后必然红；改为守端点不变量，并由注入固定时钟的纯函数测试继续覆盖「能拿到未来槽位」一支
- 新增 10 项防复发护栏（351 → 361）：全仓函数级 import 幽灵符号 AST 扫描、迁移入口必须用复数 `heads`（文本层 + 行为层）、口令透传与 trust 双路径、测试不得在未注入时钟时断言具体槽位
- 版本五处对齐 0.30.1；`hertz.spec` 的 `faster_whisper` 排除与 `--extra asr` 话术清理**刻意留到 v0.31**（引擎入包一并做，本轮加入会立刻跑红）

## [v0.30.0] - 2026-09-23
### 创作者工坊战略整合发布（v0.23 → v0.30 一轮收口）

本轮零新功能，为「从内容工厂到创作者工坊」战略（D-191）的四项能力做整合发布。

- 脚本工坊 MVP（D-192）：语音草稿 → faster-whisper 本地转写 → 逐句打磨（拖拽排序 / 朗读时长预估 / TTS 试听 / 纯文本直录 / 草稿暂存）→ 入库，产出直连既有 TTS→字幕→合成下游，下游零改动；作为第六个 tab 接入流水线导航
- 智能路由阶梯降级 + 规则评分（D-193）：多信号启发式评分高置信免 LLM；预算 critical/exceeded 时评分强制本地启发式，exceeded 时自动批次跳过评分（人工仍可触发）——降级路径有日志可追
- 创作资产（D-194/D-195）：素材 sidecar `<name>.meta.json` 承载笔记与灵感片段（`{t0,t1,label}`，非法条目丢弃不报错）、素材组合预览；视觉风格预设表 `style_presets`（wave25），套用只写创意子集、不动栏目归属字段
- 半自动运营面板（D-196/D-197）：制作优先级 `items.priority`（wave26，默认 0 与存量行为等价）打通「批量队列拖拽排序 → 落库 → 取件按降序」全链路；发布日历栏目色彩标记；流水线壳 Enter 展开焦点卡
- 地基巩固收口（v0.23）：media.py 2141→648 行（producers/ 13 域文件）、usePipelineExecution 拆为 Data/Actions/Events 三 hooks、前端全局错误边界 + unhandledrejection、script_json 读写两侧收敛至 sk 契约
- 修复：固化后端首启在多 head 现状下抛 `Multiple head revisions are present`（仅全新数据库复现，dev 库已 stamp 双 head 故长期隐身）——启动器迁移目标 `head` → `heads`，未改动任何迁移文件，新库终点与开发库一致（D-198）
- 版本对齐：`backend/config.py` / `electron` / `frontend` / 根 `package.json` / `pyproject.toml` 五处同步 0.30.0（D-185 教训清偿：此前打包版本停在 0.21.0 而 CHANGELOG 已到 0.22）
- 已知限制（未在本轮解决）：macOS 未签名，dmg 需手动下载且无自动更新；CI 仅 mac arm64 单矩阵，win/linux 未真机验证

## [v0.22.0] - 2026-08-24
### 栏目化内容工厂（非破坏性）
- 翻译引擎可插拔：本地 Opus-MT en→zh（免费离线，ctranslate2 推理零新增重依赖，模型约 300MB 首用自动下载，支持 hf-mirror 镜像端点）与 API 三步法随时切换；本地失败自动回落 API
- 字幕缓存复用：重制作时脚本未变直接复用已翻字幕，不再重复消耗翻译 API（此前一次翻译实际为三步法 ×3 次调用）
- 制作前能力预检（D-190）：翻译开而本地引擎未就绪→明确报错阻断；配音开而 TTS 未配置→阻断；ASR/LLM 缺失→警告放行并记录 produce_warnings；依赖矩阵新增 local_mt/whisper_model/llm/telegram 四条目（DepsCard 琥珀态三色）
- 环境退化即知：deps 快照 diff → Telegram 告警（签名去重，启动首跑仅建基线）；sentencepiece 升主依赖（修复 uv run 无 extras 时本地翻译静默失效）
- service_publish 按域拆分两批：StatsMixin（统计回捞）/ PrepOpsMixin（预处理单条操作）/ ScheduleMixin（排期过审日历）/ PromotionMixin（策略转正引擎+影子模式+自动发布 tick）各自独立——PublishMixin 1039→347 行纯留发布执行域
- service_publish 按域拆分第一批：StatsMixin（统计回捞）/ PrepOpsMixin（预处理单条操作）/ ScheduleMixin（排期过审日历）独立文件，发布核心与队列策略留驻
- 翻译彻底去 API 化：LLM 三步法与字幕逐段 LLM 批量翻译移除，Opus-MT 为唯一引擎（失败回退原文）；术语表功能整体下架（本地引擎无注入点，表结构经 wave21 迁移删除）
- 降级可观测性：模型下载多端点重试+单次告警；ASR/本地 MT 失败带原因日志；旁白回退字幕在审核卡显式 ⚠️ 标注（不再静默冒充正常字幕）；设置页一键下载本地模型

- 多源采集路由：裸通道名兼容存量 Reddit 源；新增 `ai-story/<主题>`（LLM 直产文字故事种子，成本闸 per_tick=2）与 `rss/<名称>`（通用 RSS/Atom 文本源）两类零凭证采集器
- 栏目实体（channels 表）：源池 × 固定音色 × B 站分区 × 简介模板 × 标签 × 标题风格 × 人设提示词 × 片头配置 绑定单元；条目经 `items.channel_key` 自动归属
- 固定音色优先级链：栏目 > 注册表 tts 角色 > 内容自适应
- 动态标题卡片头：按主片参数编码前置 concat，三重降级，成片时长自动计入排期
- 包装注入：标题风格提示词 / 栏目标签置顶 / 简介模板渲染 / 分区覆盖
- 设置页栏目管理卡 + `/api/channels` CRUD

## [v0.21.0] - 2026-08-23
### P0 安装即用闭环
- PyInstaller 后端固化：单入口（建库 → 迁移 → uvicorn），onedir 产物随应用分发
- 内嵌 PostgreSQL：首启自动下载发行包、initdb/pg_ctl 托管、动态端口、退出随停；外部库可经环境变量接管
- Electron 打包态运行固化二进制；`HERTZ_USER_DATA` 隔离钩子
- CI：tag 触发 mac arm64 构建并发布 GitHub Releases
- ffmpeg 内置兜底（imageio 构建，含 libass）；冷启动归因打点

## [v0.20.0] - 2026-08-22

工程健康轮：SettingsPage 拆分 + 成本聚合性能防线。

### 变更

- **SettingsPage 拆分**（1332 行 → 265 行主壳 + 分区文件）：
  `sections/shared.tsx`（SectionProps 契约 + PathField）/ `GeneralSection`（健康看板/
  语言主题/路径）/ `AiSection`（功能映射/供应商/角色/单价·币种·预算/人设/术语表）/
  `PipelineSection`（采集·热点监控·源池·自动发布·策略·TG·字幕语言·Reddit·B 站状态·依赖）/
  `settingsCards`（PublishStatusCard/DepsCard 随迁）。form 草稿与 save 留主壳统一持有，
  外部 import 路径不变
- **ai_calls 聚合防线**：内存聚合行数硬上限 2 万行（取最近），summary 如实标注 truncated
- **PipelineView（1355 行）拆分列入下一轮**——本轮聚焦 SettingsPage 保证质量

## [v0.19.0] - 2026-08-22

数据飞轮一期补完（VidPal feedback loop 精华借鉴）+ Telegram 周报 + bot 测试网。

### 新增

- **频道洞察**（`pipeline/insights.py`）：近 30 天已发布表现 → Top5/Bottom5 对比
  喂给 LLM → 结构化洞察（受众偏好/有效钩子/应避开题材/建议）落 `channel_insights`
  表（历史保留）；**注入评分 rubric 与脚本 prompt**——评分向本账号受众校准；
  冷启动保护（<5 条拒绝生成）；Dashboard「频道洞察」卡 + 手动重新分析按钮
  （成本可控不做自动周期）
- **Telegram 周报**：每周一次产能/AI 成本/最高播放/队列存量摘要推送
  （7 天节流，bot 启用时默认开，可关）

### 变更

- **审核推送排序改最新优先**（seq desc）：修复历史积压条目占满每轮推送窗口、
  「饿死」新条目的真实缺陷（FIFO 待办语义在积压场景失效——审核员关心新内容）；
  已通知排除下沉 SQL NOT IN 子查询
- **测试**：telegram bot 5 项契约（回调解析/推送去重/轮询分发/chat 隔离）
  + 洞察生成与注入集成；全文件清理 fixture 模式推广

## [v0.18.0] - 2026-08-22

移动化 · 数据飞轮 · 信任建立——第三轮同赛道调研落地四件套。

### 新增

- **Telegram 审核 Bot**：待审条目推送封面卡片（multipart 直传）+ inline 键盘
  ✅通过 / ↩️打回预处理 / ❌拒绝；**手写 long-polling 客户端零公网暴露**
  （本地桌面安全模型契合）；只响应配置的 chat_id（最小信任面）；
  `tg_notifications` 表去重重启不重推；预算告警复用同通道
- **策略影子模式**：`pipeline_strategy_dry_run` 照常计算转正计划但不落库，
  QueueView 展示「影子计划」（标题/排期）——观察满意后关闭即无缝切真实执行
- **发布日历热力图**：日历格按当日已发布数着色（GitHub contribution 风格）+ 角标计数
- **频道人设记忆**：`channel_persona` 注入脚本与标题生成 prompt 尾部
  （翻译不掺调性保持忠实）；设置 → AI 人设 textarea

## [v0.17.0] - 2026-08-22

预算阶梯提醒（Helicone 精华借鉴，第二轮调研落地）+ service.py 架构拆分（D-168 清偿）。

### 新增

- **月度预算阶梯**：`cost_monthly_budget`（报表币种计，0=不启用）——自然月累计
  AI 花费达 50%/80%/95% 三档时成本页顶部横幅提示（warning/critical/exceeded，
  只警示不阻断）；设置 → AI 单价卡内配置

### 变更

- **service.py 拆分为四域 Mixin**（D-168 架构债清偿）：1805 行单文件 →
  196 行运行控制核心 + review(审核预处理)/publish(发布·队列·策略·排期)/
  archive(归档备用库)/queries(查询看板) 四域文件；
  外部 import 路径不变、295 测试安全网全绿验证零行为变化

## [v0.16.0] - 2026-08-22

热点监控通道（第二轮同赛道调研落地，TrendRadar 词法精华借鉴）。

### 新增

- **采集源第二形态「主动雷达」**：对指定 subreddit 以独立高频间隔拉取
  rising/hot 排序，三段词法预筛后才入库——普通词任一命中 / `+必须词` 全含 /
  `!排除词` 一票否决，另支持 Reddit 分数门槛。把评分额度花在源头更可能爆的
  内容上；命中条目仍走正常评分与审核流程（不绕过闸门）
- 设置 → 流水线「热点监控」子区：开关/订阅列表/排序/间隔/三组关键词/分数门槛

### 设计决策

- 词法预筛以 `filter_fn` 注入 `run_collect`（collect 步骤不知道 watch 语义——职责单一）
- 监控节流并入 collect tick 由 engine 属性判断，与 auto_collect_minutes 解耦；
  依赖自动采集 tick 存在（关闭自动采集时手动运行链也会触发）

## [v0.15.1] - 2026-08-22

失败→修复建议映射（蚁小二 CLI 精华借鉴，同赛道调研落地第四项）。

### 新增

- **异常区修复建议**：失败条目按 `error_class` 显示人话操作指引
  （限流→稍后重试 / LLM→查供应商余额 / ffmpeg→重装命令 / 源失效→建议拒绝…）；
  失败分类看板的重试按钮 hover 同样带出该类建议。未知分类静默不显示。

## [v0.15.0] - 2026-08-22

质量与 ROI 三件套（同赛道产品调研落地，见调研报告：VideoLingo / Helicone / MoneyPrinterTurbo 精华借鉴）。

### 新增

- **三步翻译法**（VideoLingo 精华）：旁白文本 直译 → 反思审校 → 意译定稿——
  任一步失败降级上一步结果不阻塞产线；开关 `pipeline_translate_three_pass`（默认开）。
  字幕批量保持单步 + 术语注入（20 条/批 ×3 成本不可接受）
- **翻译术语表**（结构化表 + UI）：`glossary_terms` 表 + `/api/glossary` CRUD +
  设置 → AI「翻译术语表」管理区（启停开关/搜索/AI 辅助提取候选）；
  术语自动注入全部翻译 prompt（上限 100 条，updated_at 优先）
- **条目成本 ROI**（Helicone 单位经济借鉴）：成本页新增「条目成本 ROI」表——
  每条视频的 AI 总成本 × 播放量 × 千次播放成本（publish_stats 联动）；
  孤儿关联不计入 ROI 视图但计入总花费
- **标题 N 选 1**（MoneyPrinterTurbo 精华）：title_and_tags 单次调用产出 3 个差异化
  候选标题落库 `bili_title_alternatives`；发布卡标题行 ‹› 循环切换选用（点击即保存）

## [v0.14.1] - 2026-08-22

成本页体验四项：执行历史溯源跳转 / hover 操作 / 看板+历史两块布局 / 报表默认人民币。

### 新增

- **执行历史溯源**（`task_id = "item:<uuid>"` 约定）：评分/脚本/标题包装/旁白翻译/字幕翻译五个环节的调用点全部携带条目关联——明细行解析出条目标题与产物目录绝对路径，hover 操作「查看产物」一键跳转 资源 页对应目录；条目已删除自动降级为无关联
- **hover 操作**：历史行悬浮显示「查看产物」+ 复制模型名
- **报表币种**：默认 CNY（汇率可配），设置 → AI → 模型单价卡内选择币种与汇率；概览附日均花费；头部显示币种徽章

### 变更

- **成本页两块式布局**：上「看板」（概览卡行 + 环节分布 | 日趋势 + 按模型分布 双列）、下「执行历史」（表头吸顶内滚 + 分页）
- 测试桩适配：Item 桩补 id 属性（溯源关联需要）

## [v0.14.0] - 2026-08-22

成本控制——独立顶级菜单，透视每一个产生实际费用的 AI 环节。

### 新增

- **「成本控制」页**（`/cost`）：区间切换（7/30/90 天）+ 概览卡行（花费/调用/输入·输出 tokens）+
  **按环节分布**（评分/旁白脚本/标题包装/翻译/编排/对话——调用数、tokens、金额、占比条、点击筛选）+
  每日趋势迷你图 + **执行历史明细表**（时间/环节/模型/tokens/耗时/金额/状态）+ 未配价模型警告 +
  单价管理入口（跳设置 → AI）
- **计价与聚合层 `backend/ai/costs.py`**：`estimate_cost` 纯函数（美元/百万 tokens × 用量）+
  `aggregate_costs` 内存聚合；`GET /api/ai/costs?days=&domain=&limit=&offset=` 端点
- **费用环节归因补齐**：`TaskRouter.chat_messages` 开放 `caller` 参数——翻译两处标
  `operation="translate"`、编排域三处标 `caller="orchestrator"`；未知 operation 原样透传作环节 key（新工序免改代码）
- **执行历史服务端筛选与分页**：点击环节条目按 `domain` 参数重查（数据完整不截断），
  明细 50 条/页翻页；本地日切逻辑收敛至 `infrastructure/timeutils.local_day_str`（此前四处内联同构）

### 设计决策

- **查询时按当前单价动态计算（D-176）**：ai_model_prices 为唯一真相源，改单价追溯重算历史报表；
  ai_calls 只存 token 事实不入库价格快照。未配价模型的桶金额显示 None（未知 ≠ 免费），
  概览给出 coverage（计费覆盖率）
- 口径说明内嵌页面底部：仅统计 LLM API 调用；ASR/TTS 为本地或免费通道不计费

## [v0.13.0] - 2026-08-22

发布策略引擎——B 站「逆向算法」精细化运营（账号健康度 → 动态配额 → 内容分层 → 槽位规划）。

### 新增

- **账号健康度模型**（`pipeline/strategy.py` 纯函数）：从已回捞的公开播放数据实时推导四相位——`warmup`（新号爬坡，累计 <30 条低频起步逐级加量）/ `normal` / `caution`（本周均播较上周降幅 >50% → 配额减半）/ `cooldown`（连续 2 个发布日中位播放 <10，疑似限流 → 自动停发）。数据不足不惩罚；判定附人话证据
- **动态配额**：日产能 = 相位系数 × 爬坡曲线（cooldown=0 / caution 减半 / warmup 按累计数爬坡封顶 / normal=base_daily），替代静态 `daily_limit`
- **内容分层选条目**：premier（AI 分 ≥8 优先占黄金槽）/ regular / filler（lowscore 压仓）——转正不再按入库序先来先得
- **槽位约束**：同分区最小间隔 6h（防堆量痕迹）+ 相邻条目分区去重；复用既有窗口/间隔/抖动引擎
- **QueueView「账号状态」卡**：相位徽章 + 今日配额 used/quota + 判定原因 + 近 7 日发布/播放迷你趋势
- **设置页「发布策略引擎」区**：总开关（默认关闭——关闭时行为与 v0.12 完全一致）+ 常态日配额

### 设计约束

- 零新表：账号状态是 items + publish_json.stats 的派生数据，tick 实时推导（单一真相源不变）
- 全自动但可解释：每个降速/停发决策都带证据文案

## [v0.11.10] - 2026-08-22

绕过评分直接下载（省 API 用量）+ 审核卡未评分降级。

### 新增

- **预处理「直接下载」**：discovered 阶段 header 新增批量直下按钮（`POST /pipeline/run?step=download&unscored=1`，异步队列），未评分行新增单条「直下」按钮（`POST /items/{id}/download?skip_score=1`）——API 余额不足时跳过评分环节，审核以人工判断为主
- **引擎宽松路径**：`run_batch`/`process_one` 支持 `input_statuses` 覆盖（默认仍按 `step.input_statuses`，评分先行语义不变）
- **审核卡「未评分」徽章**：无评分条目显式标注中性 Badge（AI 分/评分维度/低分标记本就条件渲染，排序 `?? -1` 兜底）——评分为辅助信号而非必经环节

### 测试

- `tests/test_download_skip_score.py`：4 个契约测试（默认拒绝/skip_score 放行/批量只拉 discovered/unscored 对其他步骤无效果）；修复 `test_chain_to_review_gate` 对同事务 created_at 排序的时序脆弱依赖

## [v0.11.9] - 2026-08-21

取消制作 + 六项体验修复。

### 新增

- **取消制作（wave11）**：制作中按钮切换为「取消」——协作式取消（模块级标志注册表 + ContextVar 活动条目 + 产线检查点 + ffmpeg 轮询终止）；取消后条目回滚 downloaded（保留原片，清半成品），不标失败；幂等端点 `POST /items/{id}/produce-cancel`
- **随机抽帧封面入口扩展**：审核卡新增（与换封面并排）；发布卡按钮由 hover 浮现改为常驻可见
- **审核卡标题显示发布标题**：`bili_title` 优先，原版英文标题降级为 meta 行 `[EN]` 小字——审核所见即发布所得

### 修复

- **发布目标误报 NOOP**：runtime allowlist 缺 `pipeline_reddit_cookies_browser` 导致设置保存整体 400、`pipeline_publish_target` 从未落盘
- **已下载默认生产方式改为直发**：produce_options 为空时默认 passthrough（部分显式设置保持翻译+字幕兜底，不被直发劫持）
- **发布卡操作区拆分**：「打回审核」独立按钮，发布 select 菜单移除打回项
- **审核页 header 分组重排**：批量｜筛选（搜索+低分池）｜排序（要素+方向+视频优先+随机）

## [v0.11.8] - 2026-08-20

批量操作分片——消除全选超限 422。

### 修复

- **批量请求按 200 分片**：后端 `BatchBody.ids`/`ArchiveBody.ids` 上限 200（AXIOM 8.1 防大查询），全选可产生 500 条 → FastAPI 422 validation error。前端 `chunkIds` 按 200 切片串行执行并聚合 ok/failed（batchAction + archive/unarchive/purge 全覆盖）

### 变更

- **ActivityPanel 三栏改两栏**：移除「实时事件」页签（SSE 同源事件已落盘系统日志），默认展示最近任务；清理 store/hook 中 logs/logSeq/appendLog 死代码与 5 个死 i18n key

## [v0.11.7] - 2026-08-14

情感垂直频道第二阶段——文字故事产线（text_only 帖 → 中文故事旁白 → 配音 → 图文合成）。

### 新增

- **text_only 采集与存储**：Reddit 文字帖（selftext ≥ 50 字）保留为 `item_type=text_only` + `selftext` 列（alembic `wave24_story_selftext`）；短正文丢弃
- **下载跳过**：text_only 无媒体，download 步骤直接分配 output_dir 并跳过（不消耗网络）
- **故事旁白产线**：`produce_story_item`——LLM 中文故事脚本（钩子开场 → 情绪曲线 → 收束，`story=True` 专用 prompt）→ edge-tts 中文配音（`zh-CN-XiaoxiaoNeural`）→ 深紫渐变背景 + 标题卡渲染 → 按字符比例切句 → 字幕烧录合成 1280×720
- **合规适配**：敏感词 Tier1 拆分 `TIER1_SAFETY`（阻断）/`TIER1_MARKETING`（广告极限词）；故事旁白走 `safety_only=True`——中文口语高频词（最/第一）降级告警而非阻断，安全红线仍强制
- **故事源入池**：`AmItheAsshole / TrueOffMyChest / offmychest / relationship_advice / relationships / JustNoFamily / BestofRedditorUpdates` 加入采集池（runtime.yaml）
- **Reddit Cookie 导出增强**：设置页可选浏览器（Chrome/Safari/Edge/Firefox/自动）导出；导出后自动检测会话 cookie（`session_cookie`，杜绝「只有匿名 edgebucket 的假成功」）并立即验证通道（hot.json 200/403），状态卡显示「已登录/未登录」徽章

### 修复

- **produce_one 对 text_only 豁免 raw_path 校验**（无原始媒体条目此前无法进入制作）
- **`_render_story_bg` `out.save` → `img.save`**（Path 无 save 方法）
- **`_compose_story_video` 补 `async` 声明**（SyntaxError）
- **ASYNCIO 清理**：compose 产物校验改 `asyncio.to_thread`（ruff ASYNC240）

## [v0.11.6] - 2026-08-13

情感垂直频道改造（搬运阶段）——源池化 + 情感适配 + 验证门禁修复。

### 新增

- **采集源池勾选 UI**：设置→流水线 升级为分组勾选（情感池/情感故事池/旧源池 + 自定义源输入），`pipeline_sources` 仍为唯一真相源
- **情感评分适配**：`DIM_WEIGHTS.emotion` 0.9 → 1.3；score prompt 引导按「共情/治愈/冲突反转/真人真事」打分，低俗/引战降分
- **情感标题句式**：title prompt 支持共情钩子（冲突前置/反差/悬念），禁低俗擦边与性别对立标题
- **情感版块分区映射**：情感向 subreddit 显式映射 tid 21（日常），从搞笑 138 迁出（单一键）
- **版本单一真相源**：`backend.config.APP_VERSION`（0.11.6），main.py 引用；pyproject/package.json 对齐（此前三处 0.1.0 漂移）

## [v0.11.5] - 2026-08-13

发布流程按用户需求重构（立即发布/简介/转载/排期/封面）。

### 新增

- **立即发布**：`publish` 支持 `now=1` → 清除 `scheduled_at` 按当前时间上传（此前带排期会延迟）
- **随机抽帧封面**：`POST /items/{id}/cover-random` + 发布卡「随机封面」按钮（5%-95% 随机位置，updated_at 触发缩略图刷新）
- **排期高峰快捷点**：ScheduleField 升级 datetime-local + 「推荐」回填完整时刻 + 当天 10:00/12:00/18:00/20:00 即点即选
- **排期当天优先**：`next_slot` lookahead 1 天（只排当天），窗口按本地时区解释（修复排到凌晨/几天后的偏差）；B 站 dtime 下限修正为 5 分钟（原 4h 过严）

### 修复

- **简介不换中文**：`bili_desc` 改为原帖标题（用户明确需求），LLM/启发式兜底同步；手动值仍优先
- **转载变自制**：publish 传 `selfmade=1` 会把 `bili_copyright` 持久化为 1——重置受影响条目为转载，发布链路保持默认转载（--source 挂来源）
- **排期积压**：清理 285 条旧批量分配的远期排期（曾被排到 8/25）；`next_schedule_slot` 只统计未发布条目

## [v0.11.4] - 2026-08-13

字幕句首逗号根因修复（用户投诉「每句翻译字幕最前方有个标点」）。

### 修复

- **ASS Events Format 缺 Name 字段**：`srt_to_ass` 的 Format 行 9 字段但 Dialogue 行 10 值，
  ffmpeg 9.0.1 会把多余字段按逗号拼进文本 → 每句渲染出前导「，」——补上 Name 字段（经
  黑底渲染 + OCR 像素级验证：`，过来听指令` → `过来听我说`）
- **移除 `{\fad(...)}` 标签**：稳定优先（用户确认），字幕硬切
- **phash 改用 raw 源片计算**：成片 phash 被字幕带/缩放主导（不同视频仅差 4 位 → 误判
  「近源成片已发布」）——raw 才反映真实内容；全库 134 条存量 phash 重算
- 回归测试补 Format 断言；验证链（渲染 + Vision OCR）修复后重产 final.mp4 确认干净

## [v0.11.3] - 2026-08-13

处理中感知（长任务反馈）。

### 新增

- `busy` 状态（itemId → {action, title}）驱动按钮 loading + 防重复提交
- 全局反馈并入底部「运行状态」折叠条（ActivityPanel）：`正在处理 N 项 · 制作中《标题》`
- 后端 `process_one` 开始即发 SSE `job_step` + 日志

## [v0.11.2] - 2026-08-13

字幕/翻译标点清洗强化（LLM 前导标点）。

### 修复

- `_LOCALIZE_LEAD_PUNCT` 扩展（含 `…—`）；非中文翻译 `_clean_nonzh_translation_text`
- `_split_en_sentences` 句首剥离 + 8 词硬折行；`_write_srt_cues` 非中文句首标点剥除、纯标点丢弃
- 字体默认切换霞鹜文楷（OFL 免费商用）

## [v0.10.1] - 2026-08-13

批量运行异步队列化（修复"加入队列后立即完成"）。

### 修复

- **批量制作/采集同步阻塞**：`run_batch`/`run_chain` 曾 `await self._task`——HTTP 请求
  挂住直到全部条目处理完，前端"加入队列"后瞬间全部完成、看不到排队与进度——
  现 create_task 后台执行、请求立即返回 `{status: queued}`；进度经 SSE
  （job_step / item / job_done）实时推送，任务状态经 /pipeline/jobs 轮询
- **job summary delta 从未落库**：`run_batch` 在 finally 提交后算 delta 并更新
  `job.summary` 但缺第二次 commit——同步模式下前端拿响应体掩盖了缺口，
  异步化后 jobs 列表/详情读库即暴露；补最终 summary 持久化
- **SSE item/job_done 刷新列表**：后台任务每完成一条立即 invalidate
  pipeline-queue/counts（此前仅写日志，列表要等轮询周期才更新）

### 其他

- 前端入队即时反馈 toast（`jobQueued`，zh/en）；测试隔离 fixture（后台任务
  跨测试泄漏防护）与等待模式改造（`_wait_jobs_done` 等 running=false——job
  落库 COMPLETED 后任务仍有收尾步骤）

## [v0.10.0] - 2026-08-13

字幕/翻译数据源语义修正：基于视频原声（用户明确「视频中的人说的话」），旁白文案仅作回退。

### 修复

- **字幕/翻译基于简介派生文案（语义错误）**：此前字幕与翻译的文本源是 AI 按标题/简介生成的旁白文案，仅「翻译且不配音」组合走原声 ASR——现统一为视频原声为第一数据源：
  - 字幕生产方式 = 原声转写（保留原声语言与时间戳，不再去英文标点）
  - 翻译生产方式 = 原声转写 → 逐段翻译成目标语言（保留原声时间戳）
  - 配音 + 字幕组合同样优先原声字幕（此前被 `not want_voice` 排除）
  - 原声缺失（图片帖/静音）/ ASR 通道不可用/失败 → 回退旁白文案字幕（原行为保留）
- **中文原声视频绕翻译**：转写已含中文且目标为中文时跳过 LLM 翻译（原文即目标语言）
- **SRT 标点清洗误伤英文**：`_write_srt_cues` 无条件去标点曾把 `Hello, world!` 洗成 `Helloworld`——清洗仅对中文本体生效

### 其他

- 新增测试 3 例：translate=False 保留原声原文、中文原声跳过翻译、配音模式字幕仍走 ASR

## [v0.9.0] - 2026-08-13

CandleBone 对齐第三轮：成片混流 / 字幕烧录三级降级 / B 站定时门槛（详见 docs/DECISIONS.md）。

### 对齐

- **成片混流**（原项目 edit.py `_audio_mix_filters`）：`compose_video` 重写——侧链压缩改时间窗口音量曲线 `volume='if(between(t\,narr_start\,narr_end)\,0.22\,1.0)':eval=frame`（窗口 = 旁白实际时长，对齐 duck_floor=0.22）；旁白轨 volume=1.05 + apad/atrim 定长防 amix 塌缩；`amix duration=longest:dropout_transition=0:normalize=0`；统一 aformat(44100/fltp/stereo) + 原声缺失 anullsrc 静音轨；BGM 降音 0.08；合成后音频 < 视频 85% 带 BGM 自动重混一次（audio_guard）
- **字幕烧录三级降级**（原项目 `_subtitle_font`/`_render_cue_png`）：libass 可用 → ASS；缺失 → 逐 cue PNG overlay（PingFang/CJK 字体候选、白字 + 8 向黑描边、最多 4 行、底部留白、fade alpha in/out）；再失败 → 无字幕。烧录方式落 `script["compose_quality"]`，审计卡片提示
- **B 站定时门槛**（原项目 scheduler_utils.py `ensure_bilibili_dtime`）：距 now 不足 `pipeline_bili_dtime_min_hours`(默认 4h) + 5 分钟自动顺延，返回 `dtime_bumped_to` 并回写落库
- **pick_voice tags 修复**：旁白配音候选忽视 bili_tags（恒 None）——改为真实逗号分隔列表参与匹配

### 新增

- 测试 `tests/test_media_mix.py`（8 例：duck 窗口 / apad / normalize=0、音频守卫重混、muted -an、anullsrc、ass/overlay 分支、pick_voice tags、dtime 顺延与已满足）
- 依赖 Pillow（PNG overlay 渲染）

### 其他

- 存量工作树随本轮提交：routers 批量/重试 Body 重复定义清理、health/download/tests ruff 存量问题（F811/B007/ASYNC240/E742/F841/E501；per-file-ignores 仅限 prompt 与 XML fixture 文件）

## [v0.8.8] - 2026-08-12

AXIOM 查漏补缺（四十五：双维度审计遗留物；详见 docs/DECISIONS.md D-163）。

### 修复

- **活动面板分页错乱**：加载更多后轮询以当前页替换累计列表（§35 前端状态与渲染时序）——累计列表按 id 去重合并
- **系统日志重复追加**：until 游标进 queryKey 导致轮询反复追加历史行——加载更多改一次性请求，轮询只刷新初始页
- **i18next 不支持 ICU select**：collectRound 的 `{{err, select, ...}}` 渲染成残缺文本——拆 collectRoundOk/Err 条件渲染
- **job_detail 死接口**（§2.3 接口存在理由）：列表曾全量传 summary 但详情端点无人调用——列表轻量化（sources_ok/err 计数），展开懒加载 /jobs/{id}
- **pipelineApi.jobs 旧函数**（四十六 遗留物治理）：类型与后端新结构不一致——删除
- **日志 API 密钥脱敏**（§8.2）：message 读取时一次 scrub（token/cookie/secret=***）
- **日志全文件重复扫描**（§7.2）：mtime 缓存，文件不变跳过重读（0.07s → 0.000s）
- **日志游标校验**（§8.1）：since/until 非法格式 422；q 截断 120 字符
- **相对时间可读性**：刚发生显示"刚刚"而非孤立符号

## [v0.2.1] - 2026-08-08

原项目功能选择性同步（详见 docs/DECISIONS.md D-128）。

### 新增

- **画布多板**：板签栏（新建 / 切换 / 双击重命名 / 删除），每板独立卡片、图层与笔迹
- **图层面板**：新建 / 重命名 / 显隐 / 排序，新卡片落在激活层
- **图片卡片**：输入态或背景粘贴剪贴板图片即生成图片卡（dataURL 持久化）
- **画布导入导出**：⌘E 导出 `.revel.json`，拖入 / 文件选择导入（与 Revel 原项目格式互通）
- **画布平移**：Space + 拖拽有界平移（±260px，与卡片拖拽互斥）
- **失败分类看板**：failed 按 blocked/rate_limit/timeout/llm/tts/ffmpeg/等 10 类聚合，同类一键批量重试
- **phash 去重**：成片平均哈希指纹，发布闸门拦截同源重复投稿；存量条目批量回填脚本
- **评分成本闸门**：单次运行 / 单日 LLM 评分硬限额，超限跳过（条目保持待评分，不花 API）
- **本地排期引擎**：每日发布窗口 + 最小间隔 + 抖动，发布卡「推荐」按钮一键填充槽位
- **自动过审**：可选开启（默认关闭），超时未审条目自动 approve
- **数据源健康度**：dead / degraded / healthy 三态 + 采集失败冷却 / 熔断 + 供给告警（漏斗空 / 偏紧 / 源失联）
- **多平台导出包**：publish target 新增 `export`——成片 + 字幕 + 封面 + README 发布包，人工 / 半自动上传
- **采集韧性**：失败冷却 30 分钟、连续失败熔断 2 小时、成功清零；Reddit 排序随机轮换反 429

### 技术基础

- 迁移 wave15（error_class）/ wave16（source_state 连续失败/最后错误）
- 工序库重构（上版）：内置工序模型去锁定跟随全局、method 结构化、DEFAULT_AGENTS 并入 PHASES 单一真相源

## [v0.1.0] - 2026-08-06

首个可运行版本：AI 驱动的内容创作与自动化桌面平台。

### 新增

- **画布 Canvas**：灵感黑板，卡片 / 连线 / 语义低语提醒
- **编排 Studio**：多阶段 AI 工作流（内容研究 → 脚本 → 成片），阶段状态与产物实时可视化
  - 工序库：可编排的阶段模板（角色 / 模型 / 提示词 / 输出）
  - 策略 Brief：创作策略文档（Markdown 编辑 + 渲染预览）
  - 角色库与团队：AI 角色 → 模型分配（v4.1 简化：角色仅保留设定描述）
  - Buff / Debuff：正向与反向提示词注入（扩写 11 个内置 Buff + 5 个内置 Debuff）
- **流水线 Pipeline**：内容采集 → 评分 → 脚本 → 素材合成 → 发布（noop / Bilibili），调度器与重试
- **素材库**：
  - 下载管理（B 站 / YouTube，SSE 实时进度，断点续传）
  - 来源标签系统（下载自动打标签，按标签筛选）
  - 产物浏览（Studio / Pipeline 快捷入口，阶段产物融合展示）
  - 项目文档空间（素材根目录下 Markdown 文档的新建 / 编辑 / 删除）
- **AI 底座 v2.0**：
  - Provider 注册表（OpenAI 兼容协议，内置 DeepSeek / 硅基流动 / ComfyUI / Edge-TTS 模板）
  - 角色 → 模型路由（main / fast / embedding / image / tts），运行时可切换
  - 提示词模板库（编排 / 评分 / 图像 / 语音，支持自定义与回退）
  - 调用用量追踪（Trace 面板，流式响应计费）
  - API 密钥经 macOS 钥匙串加密存储
- **设置中心**：通用 / AI 服务 / 提示词 / 用量 / 流水线 分区管理
- 编排页语义分组导航（配置 / 角色 / 增益，行内激活贴纸）、素材根目录可配置、双语言（中 / 英）

### 技术基础

- FastAPI + SQLAlchemy（异步）+ PostgreSQL + Alembic 迁移（wave1 ~ wave10）
- React + Vite + TanStack Query + Tailwind CSS；Electron 桌面壳
- 路径安全（containment 校验）、密钥掩码、SSRF 防护等安全基线（见 axiom.md）

### 已知限制

- 桌面密钥存储目前仅支持 macOS 钥匙串（Windows / Linux 待支持）
- 发布目标仅 noop 与 Bilibili（其余待接入）

[Unreleased]: #
[v0.1.0]: https://github.com/emVisible/Hertz/releases/tag/v0.1.0
