# CAPABILITIES.md —— 共享能力契约

- 日期：2026-12-16 · 状态：`ai-text` v1 已交付（提供方 + 契约 + SDK 解析器）；**尚无消费者实装**；`actions` 标记同批接受（M4）
- 本文权威于：**共享能力的线格式、版本、故障分类与命名空间**（`docs/HUB.md` 只管 Hub 自己的端点）
- 上游：总体规格 [`specs/2026-11-01-hertz-platform-refactor.md`](specs/2026-11-01-hertz-platform-refactor.md) §4 / §7 M3
- 为什么这么取舍：[`decisions/D-239-ai-text-capability-and-consumer-reality.md`](decisions/D-239-ai-text-capability-and-consumer-reality.md)

## 1. 三条边界

1. **能力由拥有资源的应用提供。** Hertz 提供 `ai-text`：模型配置与密钥住在它自己那儿，
   端点也开在它自己后端上。消费者直接调提供方的公开 HTTP 契约——**Hub 不代理执行**，
   它只读 Arborist 的注册表并展示谁声明了什么（D-236：Hub 是控制面，不是运行时）。
2. **契约与内容无关。** `ai-text` 只负责 `messages → text`。提示词、评分规则、标题、
   人设、洞察、成本账本都不跨过这条边界；应用自己的领域语义（例如 Axiforge 的 AXS）
   也不归提供方接管。
3. **结果永远是四态，不是布尔值。** 能力端点 HTTP 永远 200，结果在 body 的 `status` 里；
   失败必须带稳定的 `reason` 码。五类常见故障各有自己的码（见 §3.3）。

## 2. 命名与版本

| 项 | 约定 |
|---|---|
| 能力 ID | 小写短横线（`ai-text`），进入 SDK 词汇表 `CAPABILITIES` |
| 契约版本 | **整数**、每个能力单独版本化（`CAPABILITIES['ai-text'].version`） |
| 请求里的版本字段 | `contract`（整数，必须 ≥1） |
| 协商 | 相等可读；**更旧仍可读**（增量变更不逼消费者升级）；`contract` 缺失/非法/大于提供方版本 → `ai_text_contract_incompatible` |
| 声明位置 | 提供方的 `app.toml` `[hertz].capabilities`（声明 = 我**实现**了它；消费者不声明） |
| 已接受的能力 ID | `health` / `deep-link` / `ai-text` / `actions`（M4 动作执行器标记，见 §3.5） |
| HTTP 方法/路径 | `POST /api/capabilities/ai-text`（能力级路径，不叫 `/api/ai/...`——那是内容应用的内部管理面） |

## 3. `ai-text` v1

### 3.1 提供方与调用方

- 提供方：Hertz 内容应用（`backend/ai/text.py` 适配器 + `backend/routers/capabilities.py` 路由）。
- 适配器只调 `TaskRouter.generate_text(messages)`：内容无关入口，不走 `score` /
  `title_and_tags` / `script` 那些带内容提示的方法，也不注入频道人设与洞察端口（D-238）。
- 成本归因留在 Hertz 自己的 `ai_calls` 表：`caller="capability:ai-text"`、`operation="ai-text"`。
  契约里**没有**成本/用量字段。M4 配对之前调用方身份不可信，成本只能记到能力级，不按应用分摊。

### 3.2 请求

```json
{
  "contract": 1,
  "messages": [
    { "role": "system", "content": "你是一个简洁的助手。" },
    { "role": "user", "content": "用一句话说明什么是 JSON。" }
  ],
  "temperature": 0.2,
  "max_tokens": 128
}
```

| 字段 | 规则 |
|---|---|
| `contract` | 必填，正整数；见 §2 |
| `messages` | 必填，1..32 条；`role ∈ {system, user, assistant}`；每条 `content` 非空且 ≤ 8000 字符；总长 ≤ 32000 字符 |
| `temperature` | 可选，数值 0..2，缺省 0.7 |
| `max_tokens` | 可选，整数 1..4096，缺省 1024 |

形状不合法（含 `messages` 为空/角色不认识/超限）返回
`{"status":"error","reason":"ai_text_invalid_request"}`，**不消耗模型调用**。

### 3.3 响应与故障分类

成功：

```json
{
  "status": "ok",
  "value": {
    "text": "JSON 是一种用键值对和数组表达结构化数据的文本格式。",
    "provider": "deepseek",
    "model": "deepseek-chat"
  }
}
```

`value.provider` / `value.model` 是**实际来源**（测试注入的 fake LLM 可能没有，客户端必须容忍缺省）。
SDK 的 `parseAiTextResponse` 会把线格式收敛成 `CapabilityResult<AiTextValue>`。

| 故障类 | `status` | `reason` | 触发条件 |
|---|---|---|---|
| 未配置 | `unavailable` | `ai_text_not_configured` | 注册表里没有可用的主模型（或 TaskRouter 尚未装配） |
| 超时 | `error` | `ai_text_timeout` | 超过 `ai_text_timeout_ms`（缺省 30s）仍未返回 |
| 凭据错误 | `error` | `ai_text_credential_rejected` | 上游模型服务拒绝凭据（HTTP 401/403）——类型化异常，不靠错误串猜 |
| 契约不兼容 | `error` | `ai_text_contract_incompatible` | `contract` 缺失/非法/高于提供方支持版本 |
| 业务执行失败 | `error` | `ai_text_execution_failed` | 上游报错、连接失败、返回空文本等执行失败 |
| 请求不合法 | `error` | `ai_text_invalid_request` | 请求体形状不合法（见 §3.2） |

客户端侧还有两个码（不由服务端产生，SDK 常量里保留）：

| 码 | 何时 |
|---|---|
| `ai_text_malformed_response` | 响应不是约定的四态形状（`parseAiTextResponse` 返回，不抛异常） |
| `ai_text_unreachable` | 消费者自己的传输层失败（没连上 / 传输超时） |

**detail 脱敏**：错误 `detail` 会抹掉 `Bearer …`、`sk-…`、`api_key=…`、URL 内嵌凭据，并截断到
160 字符。密钥不出现在响应、SDK 日志、工程文件或 Hub manifest/快照里。

### 3.4 安全现状（诚实版）

- 端点随 Hertz 后端（本机回环）运行；Hertz 现有部署只监听本机。
- **应用间配对凭据 / allowlist / 审计属于 M4**，M3 没有做。`ai-text` 目前是只读、无状态、
  不写任何应用数据的能力——但仍会消耗 Hertz 的模型额度，所以 M4 之前别把它暴露到非回环地址。
- 公共 `app.toml` 只写能力名；模型、密钥、业务配置不进 manifest，也不进 Hub 快照
  （`tests/test_hub_service.py::test_snapshot_never_forwards_secret_fields_from_manifest`）。

### 3.5 `actions` 能力（M4 动作执行器标记）

`actions` v1 **不是**一个可直接调用的数据能力（没有独立的请求/响应线格式），而是动作执行器的
声明标记：Arborist 在自己的 `app.toml` 里声明 `capabilities = ["actions"]`，Hub 的动作
allowlist 要求 `(arborist, actions, open)` 三元组里的这个能力被声明；没声明就拒绝该动作。

实际的动作线格式仍是 Arborist 的公开 HTTP 契约 `POST /api/apps/{name}/{action}`，且要求
配对凭据（`X-Pair-Client` / `X-Pair-Credential`，随机凭据首次配对登记、对端只存哈希）。
配对、撤销、审计与 CSRF 规则见 [`HUB.md`](HUB.md) §3.4 与 D-240。
M4 只允许已证明的 `open` 一个动作；不给目标应用新增动作端点。

## 4. 消费者现状（M3 的真实缺口）

规格 M3 原本让 **Axiforge** 通过 `draftDeps` 接 Hertz 的 AI 能力。但 Axiforge 已于
2026-11-25 采纳 **ADR-031「工作台不接 AI」**，删除了 `draftDispatch` / `draftDeps` /
`localLlm` 与后端 LLM 路由，定位明确拒绝「模型客户端」形态。因此：

- **没有**在 Axiforge 恢复 AI 接入——那会违反它自己的 ADR；
- M3 的两条验收（「Axiforge 走共享能力」「关闭 Hertz 后同一工程仍用原有本地路径」）
  **不适用且未实现**，本项目**不宣称 M3 全量通过**；
- 已交付的是：提供方端点、内容无关适配器、四态契约、SDK 纯解析器、五类故障判据、
  共享夹具。等出现真实消费者（新应用，或 Axiforge 另立新 ADR）再验证调用链。

## 5. 判据

| 约束 | 判据 |
|---|---|
| 消息原样转发、不注入内容提示/人设/洞察 | `tests/test_ai_text_capability.py::test_ok_matches_shared_fixture_and_forwards_messages_untouched` |
| 五类故障 `(status, reason)` 互不相同且对齐夹具 | `tests/test_ai_text_capability.py::test_five_failure_classes_are_distinct_results` |
| 超时真的被强制（不是只写了个字段） | `tests/test_ai_text_capability.py::test_timeout_is_enforced_not_just_reported` |
| 坏请求零模型调用 | `tests/test_ai_text_capability.py::test_unknown_contract_and_bad_shapes_never_call_the_model` |
| 错误 detail 不带密钥/凭据 | `tests/test_ai_text_capability.py::test_error_details_never_leak_keys` |
| 401 是类型化凭据错误，不是 Generic RuntimeError | `tests/test_ai_text_capability.py::test_provider_401_is_credential_error_not_generic_runtime_error` |
| 能力端点永远 200 + body.status | `tests/test_ai_text_capability.py::test_endpoint_returns_200_for_capability_failures` |
| SDK 解析器不抛异常、保留未知 reason | `arborist/sdk/tests/ai-text-contract.test.ts` |
| SDK 接受 `ai-text` 且有版本号 | `arborist/sdk/tests/manifest-validate.test.ts` + `arborist/tests/contract-fixture.test.ts`（Hertz 自身 manifest） |
| Hertz 声明 `ai-text` 且端点真实存在 | `tests/test_platform_boundaries.py::test_hertz_own_manifest_capabilities_all_have_real_endpoints` |
| Hub 快照不转发 manifest 里的密钥字段 | `tests/test_hub_service.py::test_snapshot_never_forwards_secret_fields_from_manifest` |
| AI 适配器仍不 import Pipeline/Monoline | `tests/test_ai_layer_boundaries.py`（扫描包含新文件 `backend/ai/text.py`） |
| 两侧读同一份线格式夹具 | `fixtures/platform/ai-text-examples.json`（pytest + SDK vitest） |

成对变异 7 组（改坏→红→还原）记录在 [`decisions/README.md`](decisions/README.md) 与 D-239。

## 6. 新增一个能力的检查单

1. 在 `arborist/sdk/src/contract.ts` 的 `CapabilityId` 与 `CAPABILITIES` 里登记 ID 与版本
   （预留项要等提供方实现后再移入 `CAPABILITIES`）。
2. 在提供方应用里实现端点：HTTP 200 + 四态 body、稳定 reason 码、输入上限、错误脱敏。
3. 在 `fixtures/platform/` 放一份线格式夹具，提供方 pytest 与 SDK 测试**同读**。
4. 在提供方 `app.toml` 的 `[hertz].capabilities` 声明它，并补一条「声明就有真实现」的判据。
5. 补一条边界判据：能力层不 import 内容业务；Hub 不代理执行、不转发密钥。
6. 至少有一个**真实消费者**跑通调用链与失败降级路径，才把这个能力记为验收通过。
