/** 平台 Hub 的类型与调用（后端 `/api/hub`）。
 *
 * 结果形状与 Python 侧 `backend/hub/contract.py:CapabilityResult` **一一对应**——
 * 这是 M2 最小 SDK 的雏形：四态判别联合，`unavailable` 不许被当成空结果或成功。
 * 改这里必须同时改 contract.py，否则 `hub` 的「不可达」会在某一侧退化成空列表。
 */

import { api } from './client'

export type HubStatus = 'ok' | 'degraded' | 'unavailable' | 'error'
export type HubAppType = 'web' | 'app' | 'menubar'
export type HubLightState =
  | 'stopped'
  | 'starting'
  | 'running'
  | 'stopping'
  | 'error'
  | 'blocked'
  | 'degraded'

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

/** 与 spec §4.3 同形的能力结果。 */
export type HubResult<T> =
  | { status: 'ok'; value: T }
  | { status: 'degraded'; value: T; reason: string; detail?: string }
  | { status: 'unavailable'; reason: string; detail?: string }
  | { status: 'error'; reason: string; detail?: string }

export const hubApi = {
  apps: () => api.get<HubResult<HubSnapshot>>('/api/hub/apps'),
  /** 当前唯一允许派发的动作（写能力要等 M4 的配对与审计）。 */
  open: (name: string) =>
    api.post<HubResult<{ app: string; action: string }>>(
      `/api/hub/apps/${encodeURIComponent(name)}/open`,
    ),
}
