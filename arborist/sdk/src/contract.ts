/**
 * 平台契约的词汇表与类型 —— 这是 SDK 的全部「事实」，其余都是校验与协商。
 *
 * 三条边界（spec §4.3）：
 * - 零运行时依赖：这里只有 type 与 const，不 import 任何包。
 * - 不认识桌面框架：没有 React / Electron / Tauri / FastAPI 的任何形状。
 * - 不碰业务：这里描述「一个应用怎么声明自己」，不描述任何应用的内容模型。
 */

/** manifest 契约版本。**整数**，只增不改（spec §4.5）；不要用 npm 包版本代替。 */
export const CONTRACT_VERSION = 1

/** 机器 ID 的合法形状。显示名随便改，这个不许改。 */
export const APP_ID_PATTERN = /^[a-z0-9][a-z0-9-]*$/

/** Arborist 的三类成员。多一类都不认，也不猜（`type` 决定「怎么启动」）。 */
export type AppType = 'web' | 'app' | 'menubar'

/** 状态灯。与 `arborist/src/shared/types.ts:LightState` 同一份词汇，只加不改。 */
export type LightState =
  | 'stopped'
  | 'starting'
  | 'running'
  | 'stopping'
  | 'error'
  | 'blocked'
  | 'degraded'

/**
 * 能力 ID 的全集。包含**已接受**与**预留**两部分：
 * 预留项（notify / files）在对应阶段落地前不许被声明，否则校验器拒绝。
 */
export type CapabilityId = 'health' | 'deep-link' | 'notify' | 'files' | 'ai-text' | 'actions'

export interface CapabilitySpec {
  readonly id: CapabilityId
  readonly version: number
  /** 声明了就必须同时给 `entry`——没有入口的深链是无处可去的指针。 */
  readonly requiresEntry: boolean
}

/** 词汇表全集（含预留项）。运行时用它判断「这个词存在吗」，`CAPABILITIES` 判断「接受吗」。 */
export const ALL_CAPABILITY_IDS = [
  'health',
  'deep-link',
  'notify',
  'files',
  'ai-text',
  'actions',
] as const satisfies readonly CapabilityId[]

// 编译期完整性：给 CapabilityId 加了新成员却没加进上面那个数组时，这一行会编译失败。
type UncoveredCapability = Exclude<CapabilityId, (typeof ALL_CAPABILITY_IDS)[number]>
export const CAPABILITY_VOCABULARY_COMPLETE: [UncoveredCapability] extends [never] ? true : never =
  true

/** 平台**当前接受**的能力。不在表里的（含预留项）一律拒绝。 */
export const CAPABILITIES: Readonly<Record<string, CapabilitySpec>> = {
  health: { id: 'health', version: 1, requiresEntry: false },
  'deep-link': { id: 'deep-link', version: 1, requiresEntry: true },
  // M3（D-239）：第一个共享业务能力的**提供方**声明（Hertz）。消费者不声明它——
  // 声明意味着「我实现了这个能力」，不是「我想调用它」。
  'ai-text': { id: 'ai-text', version: 1, requiresEntry: false },
  // M4（D-240）：动作执行器的能力声明（Arborist 提供受控动作端点）。Hub 的动作
  // allowlist 要求执行应用声明它；不声明即拒绝（spec §5.3.4）。
  actions: { id: 'actions', version: 1, requiresEntry: false },
}

/** 预留但尚未接受的能力。声明它们会让校验器以专门的原因码拒绝，而不是含糊的「未知」。 */
export const RESERVED_CAPABILITIES: readonly CapabilityId[] = ALL_CAPABILITY_IDS.filter(
  (id) => !(id in CAPABILITIES),
)

export const ACCEPTED_CAPABILITY_IDS: readonly string[] = Object.keys(CAPABILITIES)

/** `app.toml` 里的 `[hertz]` 段（扩展后的形状，spec §4.2）。 */
export interface HertzSection {
  readonly contract: number
  readonly entry?: string
  readonly capabilities: readonly CapabilityId[]
}

/** 应用自述（SDK 消费方用来声明「我是谁、我能做什么」，不落盘）。 */
export interface AppDescriptor {
  readonly id: string
  readonly title: string
  readonly type: AppType
  readonly contract: number
  readonly entry?: string
  readonly capabilities: readonly CapabilityId[]
}

/**
 * 能力调用的结果。四态**必须**可区分（spec §4.3）：
 * 「Hub 没装」「能力未声明」「版本不兼容」「执行失败」糊成一个 boolean 是这类桥接
 * 最常见的坏形状——`unavailable` 尤其不能被当成空结果或成功。
 */
export type CapabilityResult<T> =
  | { readonly status: 'ok'; readonly value: T }
  | { readonly status: 'degraded'; readonly value: T; readonly reason: string; readonly detail?: string }
  | { readonly status: 'unavailable'; readonly reason: string; readonly detail?: string }
  | { readonly status: 'error'; readonly reason: string; readonly detail?: string }

export const ok = <T>(value: T): CapabilityResult<T> => ({ status: 'ok', value })

export const degraded = <T>(value: T, reason: string, detail?: string): CapabilityResult<T> => ({
  status: 'degraded',
  value,
  reason,
  ...(detail === undefined ? {} : { detail }),
})

export const unavailable = <T = never>(reason: string, detail?: string): CapabilityResult<T> => ({
  status: 'unavailable',
  reason,
  ...(detail === undefined ? {} : { detail }),
})

export const failure = <T = never>(reason: string, detail?: string): CapabilityResult<T> => ({
  status: 'error',
  reason,
  ...(detail === undefined ? {} : { detail }),
})

/** 判别式窄化：调用方必须先问「能不能用」，再问「值是什么」。 */
export function hasValue<T>(result: CapabilityResult<T>): result is
  | { readonly status: 'ok'; readonly value: T }
  | { readonly status: 'degraded'; readonly value: T; readonly reason: string; readonly detail?: string } {
  return result.status === 'ok' || result.status === 'degraded'
}

/** 版本协商的结论。`ok` 不代表「完全一样」，只代表「我们读得懂」。 */
export type Negotiation =
  | { readonly compatible: true; readonly contract: number; readonly note: 'exact' | 'older' }
  | { readonly compatible: false; readonly contract: number; readonly reason: 'contract_newer' | 'contract_missing' }

/**
 * 契约版本协商。
 *
 * - 相等 → 可读。
 * - 更旧 → **仍然可读**：契约只做增量变更，旧应用不需要跟着升级（spec §4.5）。
 * - 更新 → 不可读：未来字段的含义我们不知道，假装能用比拒绝更危险。
 */
export function negotiateContract(
  declared: unknown,
  supported: number = CONTRACT_VERSION,
): Negotiation {
  if (typeof declared !== 'number' || !Number.isInteger(declared) || declared < 1) {
    return { compatible: false, contract: Number(declared) || 0, reason: 'contract_missing' }
  }
  if (declared === supported) return { compatible: true, contract: declared, note: 'exact' }
  if (declared < supported) return { compatible: true, contract: declared, note: 'older' }
  return { compatible: false, contract: declared, reason: 'contract_newer' }
}
