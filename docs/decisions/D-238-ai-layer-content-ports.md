# D-238 AI 适配器不 import 内容业务——三个端口在组合根注入

- 日期：2026-12-16 · 状态：已采纳

## 结论

1. `backend/ai/**` 不再 import `backend.pipeline` 或 `backend.monoline`。内容专属的三件事
   通过 `backend/ai/ports.py` 的端口由组合根（`ServiceRegistry.initialize`）注入：
   - `insight_suffix` → `pipeline.insights.ai_prompt_suffix`（评分/脚本 prompt 的频道洞察后缀）
   - `tidy_title` → `monoline.display_text.tidy`（标题/描述的展示文本清洗）
   - `tts_providers` → `{"kokoro": KokoroProvider}`（本地 TTS 连接器）
2. `KokoroProvider` 从 `backend/ai/providers/kokoro.py` 移入 `backend/monoline/kokoro_provider.py`
   ——它是 monoline 融合域的本地 TTS 引擎，不是通用 AI Provider。
3. 未注入端口时行为**中性**：洞察后缀 `""`、标题原样返回、未注册的 TTS 协议显式报错。
   不偷偷去 import 一个内容实现，也不假装增强存在。

## 背景

- 规格 M3 验收第一条是「Hertz 通用 AI 适配器不再 import Pipeline 或 Monoline」；
  M3 本体（可选 AI 文本能力）未开始，但没有这条它的「抽适配器」无从谈起。
- 现状三处反向依赖全都藏在函数体里（`router.py` 的 `_insight_suffix` / `title_and_tags`，
  `providers/kokoro.py` 的 `available/status/voices/synthesize`）。只扫模块顶层 import
  会全部漏掉——判据必须扫函数内 import，或者做运行时阻断。
- `backend/ai` 是 AI 底座（Provider Protocol、连接、密钥、角色路由），要能作为通用能力被
  别的宿主复用；`pipeline` / `monoline` 是 Hertz 内容业务。方向反了，复用 AI 就等于拖走
  整个内容域。

## 选项与取舍

| 选项 | 结论 | 为什么 |
|---|---|---|
| 全局模块级 hook（`ai.hooks.set_*`，随便谁 import 时注册） | 否决 | 隐式全局状态；测试顺序决定行为；不知道谁注册了什么 |
| `TaskRouter` 构造参数注入 + 组合根接线 | **选中** | 依赖显式可审；组合根是唯一知道内容应用的地方；单测可精确验证「没注入=中性」 |
| 把 `score` / `title_and_tags` 整批搬出 `backend/ai` | 暂不做 | 调用点全在 pipeline，搬运会动到几十处；M3 只要求「适配器不依赖业务」，端口化已满足；等抽共享 AI 文本能力时再按真实消费者决定归属 |
| kokoro 继续留在 `ai/providers`，只把 monoline 调用换成端口 | 否决 | 为保住一个包路径多加一层无意义间接；kokoro 本来就是 monoline 的引擎（模板注释写明「monoline 融合」） |
| 保留旧的 `protocol == "kokoro"` 硬编码分派 | 否决 | 等于 AI 层仍知道内容侧的协议名；改成 `tts_providers` 注册表，未知协议显式报错而不是静默落到 `edge_tts` |

## 判据

- `tests/test_ai_layer_boundaries.py`（静态 AST）：`backend/ai/**` 的每条 import——含函数体内
  lazy import——都不许指向 `backend.pipeline` / `backend.monoline`。
- `tests/test_ai_layer_boundaries.py`（行为）：装 import 阻断器的子解释器里导入 `backend.ai`
  核心模块；阻断器带对照组（`backend.monoline` 必须导不进来）。
- `tests/test_ai_layer_boundaries.py::test_registry_wires_content_ports_into_task_router`：
  `client` 夹具走真实启动路径后，`ServiceRegistry.get().ai` 的三个端口指向内容侧实现。
- `tests/test_ai_router.py::test_content_ports_default_to_neutral`：未注入时中性行为；
  `test_title_tidies_edge_punctuation` 显式传 `tidy_title=tidy`。
- `tests/test_ai_costs.py::test_insights_generate_and_inject`：直接构造的 `TaskRouter` 显式传
  `insight_suffix=ai_prompt_suffix`。

### 成对变异（都实测过，改坏→变红→改回）

| 变异 | 结果 |
|---|---|
| `router.py` 顶层加 `from backend.monoline import display_text` | 2 red（静态 + 行为阻断） |
| `ServiceRegistry.initialize` 不传 `tidy_title`（端口不该为空） | 1 red（接线判据） |

## 代价

- `TaskRouter` 构造面多了三个关键字参数；直接构造的测试如果依赖洞察/清洗，必须显式传入
  （`test_ai_costs`、`test_ai_router` 已改）。
- `backend/ai/costs.py` 里还有一处 `backend.integrations.telegram_bot`（成本告警回推），
  不在 M3 验收范围，未动；但若后续要让 AI 层完全独立复用，它同样要走端口。
- 端口是构造函数状态而非全局，不会在测试间串味；代价是每个新的内容增强都要在组合根加一行。

## 相关

- 总体规格：[`specs/2026-11-01-hertz-platform-refactor.md`](../specs/2026-11-01-hertz-platform-refactor.md)（§6.1 逐步进入平台、§7 M3）
- M2 决策：[`D-237-sdk-boundary-and-source-consumption.md`](D-237-sdk-boundary-and-source-consumption.md)
