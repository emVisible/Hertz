/** 平台 Hub 的类型与调用（后端 `/api/hub`）。
 *
 * 结果形状与 Python 侧 `backend/hub/contract.py:CapabilityResult` **一一对应**——
 * 这是 M2 最小 SDK 的雏形：四态判别联合，`unavailable` 不许被当成空结果或成功。
 * 改这里必须同时改 contract.py，否则 `hub` 的「不可达」会在某一侧退化成空列表。
 */

import type { AppType, CapabilityResult, LightState } from '../core/arboristSdk'
import { api } from './client'

/** 词汇表来自 SDK —— 状态灯与成员类型的**唯一作者**，前端不再抄一份。 */
export type HubAppType = AppType
export type HubLightState = LightState
export type HubStatus = CapabilityResult<unknown>['status']

export interface HubApp {
  name: string
  title: string
  type: HubAppType
  state: HubLightState
  /** 深链。后端只放行 http(s)，因此这里可能是 null。 */
  url: string | null
  line: string | null
  /** 就是当前这个应用（Hertz 内容应用）。 */
  is_self: boolean
  /** `[hertz]` 段声明的能力（M2）。空数组 = 只登记、不增强，不是「没有能力」。 */
  capabilities: string[]
  /** 应用内入口（深链）。没有 `[hertz]` 段时为 null。 */
  entry: string | null
}

export interface HubSnapshot {
  /** manifest 契约版本（整数，spec §4.5）。 */
  contract: number
  source: { name: string; base_url: string }
  apps: HubApp[]
  manifest_errors: Array<{ app: string; message: string }>
  unregistered_count: number
  totals: { apps: number; running: number }
}

/** 与 spec §4.3 同形的能力结果——直接用 SDK 的判别联合，不在这里重写一遍。 */
export type HubResult<T> = CapabilityResult<T>

export interface HubPairing {
  app: string
  paired: boolean
  paired_at: string | null
}

export interface HubPairings {
  items: HubPairing[]
}

/**
 * M4 写端点的 CSRF 防线：自定义头让跨源请求必须过 CORS 预检，而本服务只对本机前端
 * 放行（永不 `*`）。它不是身份——身份由配对凭据承担（后端持有，前端碰不到）。
 */
export const HUB_WRITE_HEADERS = { 'X-Hertz-Hub': '1' }

export const hubApi = {
  apps: () => api.get<HubResult<HubSnapshot>>('/api/hub/apps'),
  pairings: () => api.get<HubResult<HubPairings>>('/api/hub/pairings'),
  pair: (app: string) =>
    api.post<HubResult<{ app: string; paired: boolean }>>(
      `/api/hub/pairings/${encodeURIComponent(app)}`,
      undefined,
      HUB_WRITE_HEADERS,
    ),
  unpair: (app: string) =>
    api.delete<HubResult<{ app: string; paired: boolean }>>(
      `/api/hub/pairings/${encodeURIComponent(app)}`,
      HUB_WRITE_HEADERS,
    ),
  /** 当前唯一允许派发的动作（M4：需先与执行应用配对）。 */
  open: (name: string) =>
    api.post<HubResult<{ app: string; action: string }>>(
      `/api/hub/apps/${encodeURIComponent(name)}/open`,
      undefined,
      HUB_WRITE_HEADERS,
    ),
}
