# D-239 `ai-text` 能力落在提供方应用内；Axiforge 支线因 ADR-031 暂缺

- 日期：2026-12-16 · 状态：已采纳（M3 部分交付，不宣称全量验收）

## 结论

1. **`ai-text` v1 由 Hertz 内容应用提供**：`POST /api/capabilities/ai-text`。
   适配器在 `backend/ai/text.py`，路由在 `backend/routers/capabilities.py`。
   **Hub 不代理执行**——它只读 Arborist 的注册表、展示谁声明了什么（D-236）。
2. **契约内容无关**：只传 `messages → text`（+ 可选 temperature/max_tokens）。
   提示词、评分、标题、人设、洞察、成本账本留在 Hertz 内容应用；Axiforge 的 AXS 语义
   也不归 Hertz 接管。成本记在 Hertz 自己的 `ai_calls`（`caller="capability:ai-text"`），
   契约里没有成本字段。
3. **四态 + 五类故障各自 reason**：未配置（`unavailable`）、超时、凭据错误、契约不兼容、
   业务执行失败（`error`）。HTTP 永远 200，结果在 body.status；客户端侧另有
   `malformed_response` / `unreachable`。错误 detail 抹掉 `Bearer …` / `sk-…` /
   `api_key=…` / URL 内嵌凭据并截断，密钥不进响应/日志/manifest/Hub 快照。
4. **已知偏离（必须写清楚）**：规格 M3 原计划让 Axiforge 通过 `draftDeps` 接共享 AI。
   Axiforge 于 2026-11-25 采纳 **ADR-031「工作台不接 AI」**，删除了 `draftDispatch` /
   `draftDeps` / `localLlm` 与后端 LLM 路由，产品定位明确拒绝模型客户端。
   因此 M3 的 Axiforge 验收（「Axiforge 走共享能力」「关闭 Hertz 后同一工程仍用本地路径」）
   **不适用、未实现**；强行恢复 AI 会违反它自己的 ADR。M3 只交付提供方 + 契约 + SDK
   解析器与五类故障判据，**不宣称 M3 全量通过**，等真实消费者出现再验证调用链。

## 背景

- M3 前置（D-238）已把 `backend/ai/**` 与 `backend.pipeline` / `backend.monoline` 解耦：
  三个内容增强端口在组合根注入。通用 AI 底座因此可以安全地对外提供「内容无关」能力。
- 现有 `TaskRouter` 的任务方法（`score` / `script` / `title_and_tags`）带内容提示词与
  兜底逻辑，不适合跨应用暴露；通用入口只需 `chat_messages` 那一层。
- 规格 §4.3 要求四态与「不可用不得冒充空结果/成功」；§4.5 要求每个 capability
  单独版本化；§5.3 的配对/allowlist 属于 M4，M3 不能提前开写动作的口子。
- Axiforge 现状（实测 2026-12-16，`main@836da61`）：`apps/web/src/shared/api/draftDispatch.ts`
  已随 ADR-031 删除；仓内无 `draftDeps`；`backend/app/domains/llm` 仅剩空壳与遗留未提交改动。
  它不可能在不违反 ADR 的前提下成为 AI 消费者。

## 选项与取舍

| 选项 | 结论 | 为什么 |
|---|---|---|
| 由 Hertz 提供 HTTP 能力、消费者直连，Hub 只做登记/展示 | **选中** | 模型密钥与配置留在拥有它的应用；Hub 不变成运行时依赖；契约可跨进程版本化 |
| Hub 代理 `/api/hub/.../ai-text` 调用 | 否决 | Hub 成为 AI 运行时与故障中心，违背 D-236；Hub 关掉不应让能力调用多一跳 |
| 在 Axiforge 恢复 `draftDeps` 接 AI | 否决 | 违反 Axiforge ADR-031（2026-11-25）与产品定位；也没有可维护的降级路径（本地 AI 面已删） |
| 把 AI 能力塞进 Arborist Lifecycle | 否决 | Arborist 是系统 companion，不拥有模型配置/密钥，也不该扩成业务中台（spec §1.3） |
| 五类故障合并成一个 boolean/通用 error | 否决 | 处置完全不同（去配置 / 重试 / 查凭据 / 升级契约 / 查上游）；spec §7 M3 明确禁止 |
| 响应带 `provider`/`model` | **选中** | 调用方能显示实际来源；不含密钥；SDK 解析器容忍缺省 |
| 请求/响应带成本、token 用量 | 否决 | 成本归因留在 Hertz 内容应用；M4 有配对身份前也无法可信地按调用方分摊 |
| 模型/密钥写进 `app.toml` 让消费者自取 | 否决 | spec §4.2/§5.3.3：公共 manifest 不放业务配置与密钥 |
| 能力调用也做配对凭据/allowlist | 缓到 M4 | M3 的「凭据错误」指上游模型凭据；应用间鉴权是 M4 的交付面 |
| 消费者用 Hertz 的 `/api/ai/...` 内部管理路由 | 否决 | 那是内容应用的管理面（含 provider 管理端点），不是平台契约 |

## 契约落点

- 请求：`{contract: 1, messages: [{role, content}...], temperature?, max_tokens?}`；
  `messages` 1..32 条、单条 ≤8000、总长 ≤32000、temperature 0..2、max_tokens 1..4096。
- 响应：`{status:"ok", value:{text, provider?, model?}}`；失败为
  `{status, reason, detail?}`。六个服务端 reason 与两个客户端 reason 见
  [`docs/CAPABILITIES.md`](CAPABILITIES.md)。
- 适配器在调用前校验形状与契约版本；坏请求不消耗模型调用；调用用 `asyncio.wait_for`
  强制超时；`ProviderNotConfiguredError` / `ProviderCredentialError` 是 `RuntimeError`
  子类（兼容既有 `except RuntimeError`），由适配器按类型映射到不同 reason。
- `TaskRouter` 新增 `generate_text(messages)`，只走 `_collect_with_meta`（`_collect`
  的无行为变化重构），把 `provider` / `model` 带回。`_collect` 的所有旧调用签名与行为不变。
- SDK（`arborist/sdk`）：`CAPABILITIES` 接受 `ai-text` v1；新增
  `arborist/sdk/src/ai-text.ts`（类型 + `parseAiTextResponse` 纯函数，**无传输**）。
  `fixtures/platform/ai-text-examples.json` 被 pytest 与 SDK vitest 同读。
- Hertz `app.toml` 声明 `capabilities = ["health", "ai-text"]`，并补「声明即有真端点」判据。
- 未做：流式、配额/限流（除请求形状上限）、按调用方审计、配对鉴权（M4）、消费者实装。

## 判据

- `tests/test_ai_text_capability.py`（16 条）：夹具对齐、消息原样转发、五类故障互异、
  超时强制、坏请求零调用、错误脱敏、401 类型化、`generate_text` 内容无关、端点 200 语义。
- `tests/test_platform_boundaries.py`：Hertz 自身 manifest 的 `[hertz]` 只含契约字段，
  声明 `health`/`ai-text` 且两个端点都在 app 里。
- `tests/test_hub_service.py`：`[hertz]` 能力转发 + 快照不转发 manifest 里的密钥字段。
- `arborist/sdk/tests/ai-text-contract.test.ts`（17 条）+ `manifest-validate.test.ts`：
  SDK 接受 `ai-text`、解析五态/未知 reason 保留、坏形状不抛。
- `arborist/tests/contract-fixture.test.ts`：Hertz 自身 manifest 经注册表解析后能力原样带出。
- `tests/test_ai_layer_boundaries.py`：扫描面含新文件 `backend/ai/text.py`，仍不 import 内容业务。
- 共享夹具：`fixtures/platform/ai-text-examples.json`。

### 成对变异（都实测过：改坏 → 红 → 还原）

| 变异 | 结果 |
|---|---|
| `backend/ai/text.py` 去掉 `ProviderNotConfiguredError` 分支（未配置落入执行失败） | 1 red |
| 删掉 `contract > CAPABILITY_VERSION` 检查 | 2 red（单元 + 端点） |
| `wait_for` 超时改为 `None`（不设上限） | 1 red |
| `redact_detail` 不脱敏，直接回异常串 | 1 red |
| SDK `CAPABILITIES` 删掉 `ai-text`（退回预留） | 2 red（SDK） |
| SDK 把 `unavailable` 吞成 `error` | 2 red |
| `openai_compat.py` 删掉 401/403 类型化分支 | 1 red |

## 代价

- **M3 验收不完整**：没有真实消费者走过「可用→走共享能力；提供方关掉→本地降级」的完整链路。
  这不是「以后补测试就行」的小缺口——它意味着能力契约只有提供方自测与 SDK 解析器互证；
  等消费者出现时，第一个真实集成仍可能暴露契约形状问题。
- 适配器只支持非流式；`detail` 中文硬编码（reason 是机器码，detail 仅排查用）。
- 调用方身份在 M4 之前不可信：成本只记到能力级，审计里无法按应用拆分。
- `TaskRouter.generate_text` 使用 `role="main"`（强模型），调用方不能选角色；需要选模型时
  应作为 v2 的契约扩展，而不是把内部 `model_key` 暴露出去。
