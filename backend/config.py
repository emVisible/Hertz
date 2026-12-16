"""Unified configuration for Hertz.

Single source of truth for all backend settings (AXIOM §1.2).
Env vars use the HERTZ_ prefix; values may also live in a root .env file.

Config layering (AXIOM §22.3):
  1. pydantic defaults below (version controlled)
  2. .env / environment variables (secrets, deployment differences)
  3. data/runtime.yaml (RuntimeConfig: user-modifiable runtime overrides)
"""

import os
from pathlib import Path

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

# 应用版本单一真相源（v0.11.6 Axiom §1.2 修复）：后端 main.py 引用此处；
# pyproject.toml / frontend·electron package.json 在发版时对齐本值。
# ⚠️ 这一行曾长期停在 0.35.0 而包版本已是 0.36.0 —— 排查线上问题时日志里的版本号
# 会把人带偏（本次排查重启风暴时就先被它误导过一次）。`tests/test_version_drift.py`
# 现在会守住三方一致。
APP_VERSION = "0.41.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="HERTZ_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+asyncpg://hertz:hertz@localhost:5432/hertz"

    # Ports
    backend_port: int = 8787
    frontend_port: int = 3000

    # Paths
    data_dir: Path = Path("data")
    output_dir: Path = Path("output")
    # 日志目录**挂到 data_dir 下**（data/logs），不再用裸 `logs/`。
    # 理由是隔离：测试把 HERTZ_DATA_DIR 指到临时目录（tests/conftest.py），
    # 而 `log_dir` 此前是 cwd 相对路径、与 data_dir 无关——于是**测试把自己的日志
    # 写进了仓库的 logs/hertz.log**，实测一次全量测试就在生产日志里留下 77 行
    # 测试夹具文本（含一行带密钥字样的 fixture）。目录默认值跟着 data_dir 走之后，
    # 隔离才真正生效，用户也能在 data/ 下看到自己机器的日志。
    log_dir: Path = Path("data") / "logs"
    # 素材根目录：素材页浏览根（面包屑根），留空 = 当前项目目录（data_dir）
    assets_root: Path | None = None

    # Security
    secret_key: str | None = None  # set via HERTZ_SECRET_KEY; None → auth disabled/fails fast
    access_token_expire_minutes: int = 60

    # AI: LLM（v2.0 起由 Provider 注册表管理；以下字段仅用于首次启动
    # 从环境变量导入默认 DeepSeek Provider，之后以 DB 为准）
    deepseek_api_key: str = ""  # legacy alias — 新配置走 llm_api_key
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    # 通用 OpenAI 兼容配置（provider 无关）；留空则用 provider 默认值
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""

    # AI: Image generation（仅首次种子用；运行期配置以 ai_providers 表为准）
    comfyui_base_url: str = "http://127.0.0.1:8188"

    # Execution pipeline
    pipeline_publish_target: str = "noop"  # noop | bilibili | export
    pipeline_min_score: float = 6.0
    # 启发式评分引擎（v0.25）：规则先行打分，高置信免 LLM 调用（API ↓70%+）
    pipeline_heuristic_scoring: bool = True
    pipeline_collect_limit: int = 25
    # AI 原创故事源（v0.22 非破坏性扩展）：单次采集最多生成条数——
    # LLM 成本闸，防 auto_collect tick 放大费用；通道 ai-story/<主题>
    pipeline_ai_story_per_tick: int = 2
    # RSS 订阅源（v0.22）：每行 `名称|URL`；通道 rss/<名称>，仅文本型 feed
    pipeline_rss_feeds: str = ""
    # 自动采集间隔（v0.8.1）：scheduler 周期自动入库（0=关闭，仅手动）
    pipeline_auto_collect_minutes: int = 30
    # 采集源列表（v0.8.6）：真实活跃 subreddit（参考原项目冰川采集列表筛选，
    # 内容型短视频友好）；设置页可增删。注意是版块名不是排序词——
    # 旧默认 "hot" 会被 r/hot 近乎无内容 + 403 拖垮整条链路
    pipeline_sources: list[str] = [
        "Damnthatsinteresting",
        "BeAmazed",
        "nextfuckinglevel",
        "interestingasfuck",
        "ThatsInsane",
        "Unexpected",
        "Whatcouldgowrong",
        "PerfectTiming",
        "HumansBeingBros",
        "oddlysatisfying",
    ]
    # 热点监控通道（v0.16，TrendRadar 词法精华借鉴）：对指定 subreddit 以
    # 高频+rising 排序拉取，三段词法预筛（any 命中/all 全含/exclude 否决）后才
    # 入库——把评分额度花在源头更可能爆的内容上。命中的条目仍走正常评分/审核
    # 流水线（不绕过闸门）。默认关闭。
    pipeline_watch_enabled: bool = False
    pipeline_watch_subreddits: str = ""  # 逗号分隔 subreddit 名
    pipeline_watch_sort: str = "rising"  # hot/new/rising/top
    pipeline_watch_minutes: int = 15  # 监控采集间隔（分钟）
    pipeline_watch_keywords_any: str = ""  # 任一命中（空格分词）
    pipeline_watch_keywords_all: str = ""  # 必须全部包含
    pipeline_watch_exclude: str = ""  # 含任一则排除
    pipeline_watch_min_score: int = 0  # reddit_score 门槛（0=不限）
    # Telegram 审核 Bot（v0.18）：long-polling 零公网暴露——待审条目推送卡片，
    # 手机 inline 按钮过审/打回/拒绝；预算与失败告警复用同通道。默认关闭。
    telegram_enabled: bool = False
    telegram_bot_token: str = ""  # @BotFather 创建
    telegram_chat_id: str = ""  # 管理员 chat id（仅响应此 chat）
    telegram_minutes: int = 1  # 轮询/推送 tick 间隔（分钟粒度调度，poll 内部 long-poll 25s）
    telegram_weekly: bool = True  # 每周产能/花费摘要推送
    # 评分成本闸门（v0.2.1，参考原项目 Autarkeia）：单次运行 / 单日 LLM 评分硬限额，
    # 超限跳过评分（条目保持 downloaded，下轮或次日再评）——防 API 费用失控
    pipeline_score_max_per_run: int = 50
    pipeline_score_max_per_day: int = 100
    # 本地排期引擎（v0.2.1，参考原项目 scheduler_utils）：每日发布窗口 + 最小间隔 + 抖动
    pipeline_publish_windows: str = "10:00-12:00,18:00-20:00"
    pipeline_publish_min_interval_min: int = 30
    pipeline_publish_jitter_min: int = 5
    # 排期向前看几天。**默认 1 = 只排当天**（v0.11.5 的用户需求：定时发布不要
    # 定太久；窗口满则保持 holding，次日再转）。
    #
    # v0.37 曾把这个字段删掉，理由是它零读取、6 处调用点全硬传 1——一个改了不起
    # 作用的旋钮比没有旋钮更糟。v0.38 重新加回来，但这次**每个调用点都真读它**：
    #
    # 「只排当天」解决的是「别悄悄把排期推到几天后」，不是「永远不能排到明天」。
    # 而只排当天有个运营上的硬限制：**你无法制定超过 24 小时的计划**。想排一周
    # 的内容库存？做不到。跨日排期是内容生产的核心能力，不是可选项。
    #
    # 默认值保持 1，所以不配置时行为与 v0.11.5 逐字一致——变的是用户**主动**把
    # 它调大时能生效，而不是系统擅自替他决定。
    pipeline_publish_lookahead_days: int = 1
    # 排期发布硬门槛（v0.9 对齐原项目 ensure_bilibili_dtime）：
    # B 站要求 dtime 提交后 ≥5 分钟（v0.11.5 修正：原 4h 过严）；
    # scheduled_at 不足时自动顺延
    pipeline_bili_dtime_min_hours: int = 0
    # 自动发布队列（v0.12）：产能 = 每日自动发布条数上限；
    # 每天首个 tick 从预发布队列自动转正 N 条（pipeline_auto_promote_daily）
    # 到发布队列（自动分配当天窗口槽位），到点自动发布；手动发布不受限制。
    # 总开关默认关闭——开启后请确认 pipeline_publish_target 与凭据就绪
    pipeline_auto_publish: bool = False
    pipeline_auto_publish_daily_limit: int = 5  # 每日自动发布上限（产能）
    pipeline_auto_promote_daily: int = 3  # 每日从预发布自动转正条数（≤ 上限）
    pipeline_auto_publish_tick_minutes: int = 5  # 调度扫描间隔
    # 发布策略引擎（v0.13「逆向算法」）：账号健康度 → 动态配额 → 内容分层选
    # 条目 → 槽位规划（同分区间隔 + 相邻分区去重）。总开关默认关闭——关闭时
    # 转正/产能走上方静态参数（行为与 v0.12 完全一致）；开启后由策略接管，
    # cooldown 日自动停发、caution 减半、新号爬坡。详见 pipeline/strategy.py。
    pipeline_strategy_enabled: bool = False
    # 影子模式（v0.18）：策略照常计算转正计划但不落库——queue_view 展示
    # 「影子计划」建立信任，观察满意后关闭即无缝切真实执行
    pipeline_strategy_dry_run: bool = False
    pipeline_strategy_base_daily: int = 2  # 策略常态日配额（新号保守起步）
    pipeline_strategy_warmup_floor: int = 30  # 累计发布低于此 = 新号爬坡期
    pipeline_strategy_warmup_step: int = 10  # 每 N 条累计发布 +1 配额（爬坡粒度）
    pipeline_strategy_drop_ratio: float = 0.5  # 本周均播/上周均播低于此 → 配额减半
    pipeline_strategy_cooldown_floor_views: int = 10  # 发布日中位播放地板线
    pipeline_strategy_cooldown_streak_days: int = 2  # 连续地板天数 → 停发冷却
    pipeline_strategy_min_same_tid_gap_h: int = 6  # 同分区间隔下限（防堆量痕迹）
    pipeline_strategy_premier_score: float = 8.0  # AI 分 ≥ 此值优先占黄金槽
    # 自动过审（v0.2.1，参考原项目 auto_approve）：默认关闭；
    # 开启后停留审核队列超过 N 小时的条目自动 approve（人工审核仍是默认路径）
    # 同一条目最多被重试多少次（v0.38）。
    #
    # `items.retry_count` 一直在累加，却**从没有任何地方读它**——一个只写不读的
    # 计数器等于没有计数器：一个永久失败的数据源（cookie 过期、源站下线）会被
    # 无限次「重试」，每次都烧一轮采集/评分。
    #
    # 接成预算之后：超限的条目不再被自动重试捞起，人要看一眼才知道该不该处理。
    # 手动「批量重试」不受影响——那是人的决定，不是系统的自动循环。
    pipeline_max_item_retries: int = 3

    # 发布可靠性（v0.38）：瞬时失败重试 + 发布侧限速记忆。
    # 此前 service_publish 全文无 retry/backoff/sleep——一次网络抖动就等于
    # 一次**已经被消费掉的调度槽位**，那天的发布窗口直接损失，且无人补发。
    pipeline_publish_max_attempts: int = 3
    pipeline_publish_retry_base_seconds: float = 5.0
    # 限速熔断：命中 rate_limit 后冻结该目标的发布，指数退避到上限
    pipeline_publish_cooldown_seconds: int = 900
    pipeline_publish_cooldown_max_seconds: int = 3600
    pipeline_auto_approve: bool = False
    pipeline_auto_approve_after_hours: int = 12
    # B站默认分区 tid（审核未显式设置时使用；0 = 不传，用账号默认）
    pipeline_bili_default_tid: int = 201  # 201 = 知识
    # 处理语言（v0.2.7，参考原项目 locales 配置）：默认英文旁白 + 中文字幕
    # narration_lang: 旁白目标语言（edge-tts 音色对应；zh-CN = 中文旁白）
    # subtitle_lang: 字幕目标语言（zh-CN = 中文字幕；可配 en-US/ja/ko/vi/id/fil/pt-BR 等）
    # translate_source_lang: 翻译源语言（v0.8.9 翻译方向扩展——默认英文旁白翻中文；
    #   配 zh-CN 即中文旁白例子可翻任意目标字幕语言；沿用 narration_lang 时置空）
    pipeline_narration_lang: str = "en-US"
    pipeline_subtitle_lang: str = "zh-CN"
    pipeline_translate_source_lang: str = ""  # 空 = 沿用 narration_lang（默认 en-US）
    # HuggingFace 模型下载端点（国内网络可切 https://hf-mirror.com 镜像）。
    # v0.32 S4 起两个本地引擎共用这一份：「用哪个端点」是关于网络的配置，
    # 不是关于某个引擎的——两边各设一个只会让人漏设一个。
    pipeline_hf_endpoint: str = "https://huggingface.co"

    # whisper 本地模型档位（v0.32 S4）。base≈141MB(int8 CPU)，
    # tiny 中文实测不可用（D-200），故默认钉 base 且不把 tiny 摆在首选。
    pipeline_whisper_model: str = "base"
    # 数据体检间隔（v0.33 分钟）：默认 12 小时；0 = 关闭常驻巡检（手动端点仍可用）
    pipeline_integrity_minutes: int = 720

    # ASR 原声转写（v0.8.9 起，v0.10 语义：字幕/翻译的数据源 = 视频原声）：
    # 字幕生产方式 = 原声转写字幕（原声语言）；翻译生产方式 = 原声转写 →
    # 中文字幕（原声保留、无配音）。无原声（图片帖）自动回退旁白文案字幕。
    # xinference 服务未配置时用本地 faster-whisper
    pipeline_enable_asr: bool = True
    xinference_stt_base_url: str = "http://127.0.0.1:9997/v1"
    xinference_api_key: str = ""
    xinference_stt_model_id: str = ""  # 空 = 不使用 xinference STT
    # 配音（v0.8.9，对齐原项目 tts.py）：语速与旁白预算
    pipeline_tts_rate: str = "+0%"  # edge-tts rate（如 -10% / +15%）
    # 配音文本来源（v0.9）：script = 跟旁白原文（本地化后配音）；
    # subtitle = 跟中文字幕译文配音（需配合 translate）
    pipeline_tts_text_source: str = "script"
    pipeline_narration_silent_below: float = 8.0  # 视频短于此秒数不生成旁白
    pipeline_narration_min_words: int = 6  # 词预算低于此值不生成旁白
    pipeline_narration_max_words: int = 42  # 旁白词数硬上限（原项目 42）
    # 字幕样式（v0.4 B1）：ASS 参数可调——字号/描边宽/加粗/对齐(1底2中3顶)
    # v0.11.2：默认字体换霞鹜文楷（LXGW WenKai，SIL OFL 1.1 免费商用）；
    # 新增淡入淡出毫秒 + 底部留白（原项目字幕过渡参考）
    pipeline_subtitle_font_size: int = 24
    pipeline_subtitle_outline: int = 1
    pipeline_subtitle_bold: bool = False
    pipeline_subtitle_alignment: int = 2
    pipeline_subtitle_fade_ms: int = 300  # 字幕淡入淡出时长（ASS fad / PNG alpha fade）
    pipeline_subtitle_margin_bottom: int = 64  # 距视频底部留白（720p 口径）
    # 并发上限（v0.37）：原先写死在 factory/concurrency.DEFAULT_LIMITS。付费 API
    # 配高额度的用户被锁死在 4 并发、单核笔记本用户 3 个并发下载互相抢带宽，
    # 而唯一解法是改源码。字段名与 ConcurrencyLimiter 的任务族名一一对应。
    # 调度时区（v0.37）：空 = 系统本地。原先写死 Asia/Shanghai；现有作业全是
    # IntervalTrigger 所以当时没出事，但一旦注册 CronTrigger 就会与
    # pipeline.schedule 的本地墙钟窗口对不上。默认交给系统，别替用户做决定。
    # 剪贴板监控（v0.37）：Electron 每 1.5s 读一次系统剪贴板，命中 B站/YouTube
    # 链接就弹通知。原先无条件开启且无处可关——桌面应用持续读剪贴板，opt-out
    # 是应有的尊重。默认 True 保持既有行为，由设置页同步给主进程。
    clipboard_monitor_enabled: bool = True
    scheduler_timezone: str = ""
    # 成片画幅（v0.37）。原先 1280x720 写死在 5 个文件共 8 处，其中
    # compose 出的视频尺寸与 subtitles 的 ASS PlayResX/Y 必须一致——ASS 的
    # PlayRes 是字幕坐标系，两者不一致时字号与边距会静默缩放错，不报错。
    # 现在统一读 producers/resolution.py 这一个权威源。
    # 封面/标题卡不跟随：它们是独立交付物，规格与视频无关（见该模块注释）。
    # Node 22 可执行文件路径（v0.37）：monoline 的 HyperFrames 渲染要 node 22。
    # 原先只认环境变量 HERTZ_NODE22_BIN——它用了正确的 HERTZ_ 前缀却没在
    # Settings 里声明，于是设置页没有输入框，用户只能改 shell 环境。
    node_bin: str = ""
    pipeline_video_width: int = 1280
    pipeline_video_height: int = 720
    pipeline_video_fps: int = 30
    concurrency_llm: int = 4
    concurrency_image: int = 2
    concurrency_tts: int = 2
    concurrency_download: int = 3
    concurrency_pipeline: int = 2
    # 下载韧性（v0.2.9，参考原项目 download.py）：条间延迟抖动 + CDN 403 熔断
    pipeline_download_delay_seconds: float = 1.2
    # 下载资源冷却（v0.3.6 冰川式）：按媒体域指数退避冻结，base 起步、max 封顶
    pipeline_download_cooling_base_seconds: int = 300
    pipeline_download_cooling_max_seconds: int = 7200
    pipeline_cdn_circuit_403: int = 3  # 连续 403 达阈值 → 熔断
    pipeline_cdn_circuit_cooldown: int = 600  # 熔断冷却秒数
    # 评分预过滤（v0.3.0，参考原项目 _prefilter_reject）：LLM 前的廉价门槛，
    # 仅当 reddit_score > 0 时生效（RSS/空分源防误杀）
    pipeline_prefilter_min_reddit_score: int = 50
    pipeline_prefilter_min_upvote_ratio: float = 0.85
    # Reddit OAuth（v0.3.5）：匿名请求易被 403 Blocked（TLS/IP 指纹），
    # 配置官方 API 凭证后走 oauth.reddit.com 认证通道（详见 collectors/reddit.py）
    pipeline_reddit_client_id: str = ""
    pipeline_reddit_client_secret: str = ""
    # Reddit Cookie 方案（v0.8.1，参考原项目）：OAuth 个人申请困难——
    # 用浏览器登录 Cookie（字符串直填 / yt-dlp 自动导出 Netscape 文件）
    pipeline_reddit_cookie: str = ""
    pipeline_reddit_cookies_browser: str = ""  # 逗号分隔候选，空=自动 chrome/safari/edge…
    # Test/dev escape hatch: allow http(s) non-public URLs in the pipeline
    # download step (SSRF guard stays on by default — AXIOM §8.1).
    pipeline_allow_loopback_urls: bool = False

    # AI 底座 v2.0：角色 → 模型分配（provider:model），如
    #   ai_roles = {"main": "deepseek:deepseek-chat", "fast": "ollama:qwen2.5:7b"}
    # 未配置角色时 TaskRouter 回退：fast/embedding/image/tts → main → 首个可用 chat
    ai_roles: dict[str, str] = {}
    # 模型单价（v0.5 E 成本估算）：model_key → {prompt, completion}（美元/百万 tokens）
    ai_model_prices: dict[str, dict[str, float]] = {}
    # 频道人设记忆（v0.18）：账号定位/语言调性/红线——注入脚本与标题生成 prompt，
    # 保证跨视频的内容一致性（「我是谁、什么调性、绝不做什么」）
    channel_persona: str = ""
    # 运营者的自用规范与固定计划（v0.34）：**只给人看**，不注入任何 prompt。
    # 为什么不并进 `channel_persona`：那个字段会被 `ai/router.py` 拼进脚本与标题
    # 提示词，改动它等于改动产出行为；用户要的是一本「我自己的规矩和排期册子」，
    # 两者混在一起就会变成「我改个备注，视频口播跟着变」这种谁都没想要的耦合。
    # 长文本、多行，落 runtime.yaml（无新表、无迁移）。
    creator_norms: str = ""
    standing_plan: str = ""
    # 成本报表币种（v0.14.1）：单价表以 USD 计，报表按汇率换算显示
    cost_currency: str = "CNY"  # CNY | USD
    cost_usd_rate: float = 7.2  # USD → cost_currency 汇率
    # 月度预算（v0.17，Helicone 阶梯告警借鉴）：0=不启用；按自然月累计
    # ai_calls 花费（当前单价动态计价），达阈值在 Dashboard/成本页提示（不阻断）
    cost_monthly_budget: float = 0.0  # 报表币种计
    # DB 定时备份（v0.22 可见性补全）：每日 pg_dump → data/backups，滚动保留
    backup_enabled: bool = True
    backup_keep: int = 7  # 保留份数

    # 平台 Hub（v0.38.0，M1）：只读消费 Arborist 的注册表，不建第二套 supervisor。
    # 关掉它（或 Arborist 没跑）时**只有 Hub 页面**显示不可用，内容业务不受影响。
    # 端口与 Arborist 的 `~/.arborist/config.toml:port` 对齐；写错就显示「不可达」，
    # 不做端口探测（猜端口等于把配置错误美化成一个看起来正常的空列表）。
    hub_enabled: bool = True
    hub_arborist_url: str = "http://127.0.0.1:8790"
    hub_timeout_ms: int = 1200  # 一次调用一次尝试，不重试（理由见 hub/client.py）
    hub_self_app: str = "hertz"  # 列表里标「当前应用」的那个成员 ID

    # 共享能力 `ai-text`（v0.41.0，M3 / D-239）：单次调用的上限。
    # 超时是**结果的一种**（ai_text_timeout），不是异常；调用方据此降级。
    ai_text_timeout_ms: int = 30_000

    @property
    def runtime_config_path(self) -> Path:
        return self.data_dir / "runtime.yaml"


#: 曾经是默认值、后来被改掉、且用户**没有主动选过**的旧值。
#:
#: 读时丢弃，不回写文件：runtime.yaml 是用户资产，没资格替它改内容；而这些值的
#: 全部语义就是「当年那个默认」，留着只会永久遮住新默认值。
#:
#: 为什么需要这张表：v0.36 把 `log_dir` 默认值从 `logs` 改成 `data/logs`，但设置页
#: 保存的是**全量表单快照**，早在 10-12 就把当时��默认值 `log_dir: logs` 写进了
#: data/runtime.yaml。`_EffectiveSettings` 让 runtime.yaml 压过类默认值，于是那台
#: 机器上 `settings.log_dir` 至今仍是 `logs`——改默认值这件事本身被自己的历史
#: 钉死了，而且没有任何报错。
_LEGACY_RUNTIME_VALUES: dict[str, tuple[str, ...]] = {
    "log_dir": ("logs",),
}


class RuntimeConfig:
    """Runtime overrides stored in data/runtime.yaml.

    Layered on top of Settings at read time (AXIOM §22.3); written by the
    config UI. Never holds secrets (AXIOM §8.2). Cached by file mtime so
    attribute reads stay cheap. Superseded defaults are dropped on read so a
    stale pin cannot outlive the default it was echoing (see
    ``_LEGACY_RUNTIME_VALUES``).
    """

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or settings_base.runtime_config_path
        self._cached: dict | None = None
        self._cached_mtime: float | None = None

    def load(self) -> dict:
        if not self._path.exists():
            self._cached = None
            self._cached_mtime = None
            return {}
        try:
            mtime = self._path.stat().st_mtime
        except OSError:
            return {}
        if self._cached is not None and mtime == self._cached_mtime:
            return self._cached
        try:
            data = yaml.safe_load(self._path.read_text(encoding="utf-8"))
            self._cached = data if isinstance(data, dict) else {}
        except (OSError, yaml.YAMLError):
            self._cached = {}
        for field, legacy_values in _LEGACY_RUNTIME_VALUES.items():
            if str(self._cached.get(field, "")) in legacy_values:
                self._cached.pop(field)
        self._cached_mtime = mtime
        return self._cached

    def save(self, data: dict) -> None:
        # Atomic write (tmp + fsync + os.replace): a crash mid-write must not
        # leave a half-written runtime.yaml (AXIOM §17.11).
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = yaml.safe_dump(data, allow_unicode=True)
        tmp = self._path.with_suffix(".yaml.tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self._path)
        self._cached = data
        try:
            self._cached_mtime = self._path.stat().st_mtime
        except OSError:
            self._cached_mtime = None

    def get(self, name: str, default=None):
        return self.load().get(name, default)


settings_base = Settings()
runtime_config = RuntimeConfig()


class _EffectiveSettings:
    """Read-through proxy: runtime.yaml overrides shadow Settings (AXIOM §22.3).

    Services keep reading ``settings.xxx``; user-modified values from the
    config UI now actually take effect at read time.
    """

    _MISSING = object()
    # runtime.yaml 只能存字符串；这些字段在 Settings 中是 Path，读回需转换
    _PATH_FIELDS = ("data_dir", "output_dir", "log_dir", "assets_root")

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        value = runtime_config.get(name, self._MISSING)
        if value is not self._MISSING:
            if name in self._PATH_FIELDS and value is not None:
                return Path(value)
            return value
        return getattr(settings_base, name)


settings: Settings = _EffectiveSettings()  # type: ignore[assignment]
