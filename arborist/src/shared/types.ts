export type AppType = 'web' | 'app' | 'menubar'

export type LightState =
  | 'stopped'
  | 'starting'
  | 'running'
  | 'stopping'
  | 'error'
  | 'blocked'
  | 'degraded'

/** `app.toml` 的 `[hertz]` 段（平台增强）。旧成员没有这一段，`undefined` 是合法值。 */
export interface HertzInfo {
  contract: number
  entry?: string
  /** 只读：这是 SDK 解析出来的声明，消费方不许就地改它再当成「能力变了」。 */
  capabilities: readonly string[]
}

export interface AppView {
  name: string
  title: string
  type: AppType
  state: LightState
  line?: string
  icon?: string
  url?: string
  /** 只加不改：没有 `[hertz]` 的成员在这里是 undefined，消费方必须容忍。 */
  hertz?: HertzInfo
}

export interface ManifestError {
  repoDir: string
  message: string
}

export interface ListResult {
  apps: AppView[]
  errors: ManifestError[]
  configError?: string
  unregisteredCount?: number
}

export interface UpdateEvent {
  name: string
  state: LightState
  line?: string
}
