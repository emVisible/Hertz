# D-240 M4：Hub 写操作的配对、allowlist 与审计——先锁住已证明的 `open`

- 日期：2026-12-16 · 状态：已采纳（M4 垂直切片；仅 `open` 一个动作）

## 结论

1. **动作 allowlist 是三元组 `(executor app, capability, action)`**：当前唯一允许项是
   `("arborist", "actions", "open")`。`open` 是 M1 就已证明需要的动作；`start` / `stop`
   没有真实工作流，**不**提前开口子。被打开的目标成员 `name` 只是参数（做 ID 校验），
   不要求它声明 `actions`。
2. **`actions` 是新的平台能力 ID**（SDK `CAPABILITIES` 接受、version 1）：由动作执行器
   （Arborist）在自己的 `app.toml` `[hertz].capabilities` 声明；Hub 每次动作前读一次新鲜快照
   校验声明——没声明 → `200 + {status:"error", reason:"capability_not_declared"}`，零外呼。
3. **配对凭据（Hub ↔ Arborist）**：
   - 首次配对由 Hub 生成随机凭据（32 字节 `token_urlsafe`），POST 到 Arborist `/api/pair`
     （仅回环 + `X-Arbor: 1`）登记；Arborist **只存 sha256 哈希**；
   - Hub 明文存在 `<data_dir>/platform/pairings.json`（目录 0700、文件 0600）；Arborist 哈希
     存在 `~/.arborist/pairings.json`（0600）。不进 repo、日志、manifest，API 永不回显凭据；
   - 同一 client 重复配对：同凭据幂等，不同凭据 409（防别的本地进程覆盖已配对的 Hub）；
   - 动作与撤销用 `X-Pair-Client` / `X-Pair-Credential` 出示凭据，**不再把 `X-Arbor` 固定头
     当身份**（`X-Arbor` 仍作为 CSRF 防线保留）。
4. **拒绝语义按 D-236 分两层**：
   - 鉴权失败走 **HTTP 401**：本地没有配对 → `pairing_missing`（零外呼）；对端拒绝凭据 →
     `pairing_invalid`（错误凭据/撤销后）。Hub 路由把 `HubAuthError` 转成 `HTTPException`；
   - 契约范围失败仍走 **200 + body**：未声明动作 `action_not_allowed`、未声明 capability
     `capability_not_declared`、上游不可达/超时/坏应答沿用 M1 四态；
   - CSRF/来源失败走 **HTTP 403** `request_forbidden`。
5. **撤销**：`DELETE /api/hub/pairings/arborist` 先带凭据让 Arborist `/api/unpair` 删哈希；
   对端成功或已不认（401）→ 删本地记录并回 200；对端不可达 → **保留本地**并回 503（不能在
   目标还认旧凭据时假装撤销成功）。撤销只影响写动作；`/api/apps` 只读与 Arborist 门户不受影响。
6. **审计摘要**：`<data_dir>/platform/audit.jsonl`（0600）每次动作尝试一行：
   `{ts, source, target, action, status, reason?, executor?}`。`source` 当前固定 `hertz`
   （Hub 宿主）；**不含**请求体、凭据、prompt、路径。`GET /api/hub/audit?limit=` 读回摘要。
7. **浏览器防线**：所有 Hub 写端点（动作 / 配对 / 撤销）要求自定义头 `X-Hertz-Hub: 1`
   （跨源必须过预检，而 CORS 白名单只有 `http://localhost:{frontend_port}`，永不 `*`），
   且带 `Origin` 时必须是本机前端来源（`null` 放行：Electron 打包态 `file://`）。这套头是
   CSRF 防线不是身份；身份由配对凭据承担。前端 `api.post/delete` 支持附加头，`hubApi` 统一带。
8. **范围诚实说明**：本切片只授权/审计已证明的 `open`；没有新增「目标应用自己的动作端点」
   契约，也没有给任何 app 声明新的动作。Arborist 是执行器（受控动作端点 + 自身门户），
   「动作通过公开契约进入目标应用」在 M4 的落点是 Arborist 既有的 `POST /api/apps/{name}/open`
   公开 HTTP 契约（spec §5.3.6 允许的既有受控动作）。把某个具体应用动作（如「打开指定工程」）
   接进来必须等 M6 的真实工作流验证，不为假想做 RPC。

## 背景与事实

- M1–M3 后 Hub 只有 `GET /api/hub/apps` 与 `POST /api/hub/apps/{name}/{action}`（`open`），
  靠 `X-Arbor: 1` 与动作白名单保护；没有身份、没有审计、没有撤销。浏览器侧虽有 CORS，
  但写端点没有强制自定义头（表单式简单请求可绕过预检）。
- Arborist 的动作端点原本只校验 `X-Arbor: 1`，任何本地进程都能直接 `curl` 触发
  （`start`/`stop`/`open`）；门户同源 JS 直接 POST `open`。
- 规格 M4 要求配对凭据（随机值、0600、不进 repo/日志/manifest）、按应用+能力+动作的
  allowlist、审计摘要、撤销以及跨源/CSRF 回归测试；同时要求动作经公开契约进入、不直接
  操作目标数据库。当前没有第二个真实需要写动作的应用，因此先把已证明的 `open` 锁好。
- 门户是 Arborist 自己的同源页面：不能要求它持有 Hub 的配对凭据。做法是每次启动生成一把
  内存令牌（随机、不落盘、不跨源可读），注入门户 HTML，页面写动作时随头出示；它不属于
  Hub 配对，撤销 Hub 配对不影响门户。

## 选项与取舍

| 选项 | 结论 | 为什么 |
|---|---|---|
| 给 `start`/`stop` 一起放开到 Hub | 否决 | 没有证明需要；spec 要求「仅把已证明需要的动作纳入 Hub」 |
| 要求目标成员声明 `actions` 才允许 `open` | 否决 | 旧成员（含没有 `[hertz]` 的）会立刻打不开，违背「旧清单继续可工作」；执行器是 Arborist |
| Hub 保存凭据哈希、Arborist 存明文 | 否决 | Hub 要出示凭据，必须能还原；对端只验证，存哈希足够且更安全 |
| 两边都存明文 | 否决 | 对端无必要暴露可直接出示的凭据 |
| 配对/撤销失败时也删本地记录 | 否决 | 对端还认旧凭据时你只是「这边不用了」，不是撤销；保留重试是唯一诚实做法 |
| 固定头 `X-Arbor` 继续当写动作身份 | 否决 | spec §5.3.2 明确「不以固定请求头充当身份」；现在固定头只管 CSRF |
| Hub 写端点用 200+body 返回配对失败 | 否决 | D-236 已写明 M4 鉴权是 HTTP 401/403 例外；前端按 ApiError.message（reason 码）提示 |
| 审计记请求体/凭据以便排查 | 否决 | spec §5.3.7 与 M4 验收明确不记录敏感正文；审计只要摘要 |
| 门户也走 Hub 配对 | 否决 | 门户是 Arborist 自定义的同源页面，不是平台客户端；给它每启动一把内存令牌即可，不落盘 |
| 撤销时不通知对端 / 只删本地 | 否决 | 旧凭据在对端仍然有效；测试 `test_revocation_invalidates_old_credential_immediately` 会红 |
| 把动作目标直接接到目标应用 HTTP 端点 | 延后 | 目标应用多无本地 HTTP 服务（spec §4.4）；等真实动作需求（M6）再按目标应用契约加入 |

## 判据

- `tests/test_hub_authorization.py`（16 条）：配对落盘权限 0600/目录 0700 且不回显凭据、
  未配对 401 零外呼、错误凭据 401 不重试、未声明 capability 200 错误且零动作外呼、
  未声明动作、撤销立即失效且只读不受影响、对端不可达撤销保留本地 503、目标报错不重试、
  三个写端点 CSRF 头与 Origin 拒绝、可信 Origin 放行、CORS 预检不批外源、
  审计摘要字段/脱敏/0600、配对文件损坏 fail-closed、审计坏行容忍与换行截断。
- `tests/test_hub_client.py`（新增 3 条）：凭据头真的发出、缺失/错误凭据映射 `pairing_invalid`、
  配对/撤销往返、错误凭据不能撤销。
- `tests/test_hub_api.py`：既有 `open` 流程加上配对与 CSRF 头；未声明动作零外呼仍守。
- `tests/test_hub_service.py`：动作派发带凭据与审计、未声明动作零外呼、无效 ID 零外呼。
- `arborist/tests/pairing.test.ts`（5 条）：哈希存储/0600、幂等与冲突、非法输入、unpair、损坏文件。
- `arborist/tests/httpapi.test.ts`（7 条）：写动作必须配对（缺失/错误 401）、配对/撤销往返与冲突、
  配对端点自身的 `X-Arbor`/body 校验、门户令牌注入与门户写动作、只读不受影响。
- `arborist/tests/contract-fixture.test.ts`：Arborist 自身清单声明 `actions` 且可解析。
- `arborist/sdk/tests/manifest-validate.test.ts`：SDK 接受 `actions` v1。
- `frontend/src/pages/hub/HubPage.test.tsx`：配对条未配对/已配对/撤销/失败提示；401 `pairing_missing` 可见。
- `tests/test_platform_boundaries.py`：`backend.hub.pairing` 与 `backend.hub.audit` 进入平台包
  import 阻断判据（不依赖业务模块/数据库/进程管理）。

### 成对变异（都实测过：改坏 → 红 → 还原）

| 变异 | 结果 |
|---|---|
| `service.py` 删掉未配对拒绝 | 2 red |
| `service.py` 删掉 capability allowlist 检查 | 1 red |
| `contract.py` 把 `start`/`stop` 加进 allowlist | 4 red |
| `routers/hub.py` 撤销时只删本地、不通知对端 | 1 red |
| `routers/hub.py` 删掉 CSRF 自定义头校验 | 3 red |
| `service.py` 停写审计 | 5 red |
| `routers/hub.py` 配对列表回显凭据 | 2 red |
| `arborist/pairing.ts` 跳过凭据校验（配过就认） | 4 red（Arborist） |
| SDK `CAPABILITIES` 删掉 `actions`（退回预留） | 1 red（SDK） |

## 代价与已知边界

- **配对初始化是本地信任级**：`POST /api/pair` 只靠回环 + `X-Arbor` + 冲突保护，没有交互式
  确认界面；同一用户下的本地进程仍可抢先配对。它挡的是跨源浏览器与拿着错凭据的调用方，
  不是同用户恶意进程。要更强需先有用户确认 UI/系统钥匙串（留后续）。
- 只保护 `open` 一个动作；目标应用自己的写动作端点尚未存在，后续接入要扩展 allowlist
  与 `actions` 执行器契约，而不是复制这套逻辑到各应用。
- Hub 每次动作多一次 `GET /api/apps`（读能力声明），代价是每次 +1 跳；换来不缓存会腐烂的
  声明。超时沿用 `hub_timeout_ms`，不重试。
- 配对凭据只存在本机用户配置；换机器/换 data_dir 后要重新配对（重新点配对即可；若对端仍有
  旧哈希且凭据不同会 409，需要删 `~/.arborist/pairings.json` 或先恢复旧 Hub 文件）。
- 审计是本地 JSONL，没有轮转/签名；它满足「有摘要可查、不记敏感正文」，不是防篡改账本。
