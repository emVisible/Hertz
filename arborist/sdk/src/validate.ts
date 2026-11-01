/**
 * 校验器：把「这份 manifest 能不能被平台接住」变成一个**可判的结论**。
 *
 * 它服务两类调用方，判断标准故意不同：
 *
 * 1. **注册表（Arborist）**：只想问 `[hertz]` 段有没有问题。基础字段（name/type/open）
 *    由注册表自己校验——那是既有行为，换成 SDK 的错误文案会破坏旧测试与旧经验。
 *    所以这里暴露 `validateHertzSection()`。
 * 2. **应用自己（一致性测试）**：想在上线前证明「我声明的能力我都实现了、契约版本
 *    也对得上」。所以这里也暴露 `validateManifest()`。
 *
 * 一条贯穿全文件的原则：**错误必须能指认到「哪个应用、哪个能力」**。只说「capability
 * 不合法」的错误，在成员多起来之后等于没说（spec §7 M2 的验收就是这么写的）。
 */

import {
  ACCEPTED_CAPABILITY_IDS,
  ALL_CAPABILITY_IDS,
  APP_ID_PATTERN,
  CAPABILITIES,
  type AppDescriptor,
  type AppType,
  type CapabilityId,
  type HertzSection,
  type Negotiation,
  negotiateContract,
} from './contract'

export type IssueCode =
  | 'manifest_not_object'
  | 'app_id_missing'
  | 'app_id_invalid'
  | 'app_type_invalid'
  | 'hertz_not_table'
  | 'contract_missing'
  | 'contract_newer'
  | 'capabilities_not_array'
  | 'capability_unknown'
  | 'capability_not_accepted'
  | 'capability_duplicated'
  | 'entry_required'
  | 'entry_invalid'

export interface ManifestIssue {
  readonly code: IssueCode
  /** 出错位置：`hertz.capabilities[1]` 这种，便于对回文件。 */
  readonly path: string
  /** 一句话说清「哪里不对、该怎么改」。 */
  readonly message: string
  readonly appId?: string
  readonly capabilityId?: string
}

const APP_TYPES: readonly AppType[] = ['web', 'app', 'menubar']

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v)

const isCapabilityId = (v: string): v is CapabilityId =>
  (ALL_CAPABILITY_IDS as readonly string[]).includes(v)

/**
 * 把错误压成一行，给注册表的 `errors[].message` 用。
 *
 * 每条都带 `app=` / `capability=` 前缀：成员一多，「capability 不合法」这种没有主语
 * 的错误等于没说（spec §7 M2 的验收就要求错误能指出应用 ID 与 capability ID）。
 */
export function describeIssues(issues: readonly ManifestIssue[]): string {
  return issues
    .map((issue) => {
      const who = [
        issue.appId ? `app=${issue.appId}` : '',
        issue.capabilityId ? `capability=${issue.capabilityId}` : '',
      ]
        .filter(Boolean)
        .join(' ')
      return `[${issue.code}]${who ? ` ${who}` : ''} ${issue.message}`
    })
    .join('；')
}

/**
 * 只校验 `[hertz]` 段。返回空数组表示「这一段没问题」——**包括整段不存在**：
 * 旧 manifest 不写平台字段是合法状态，不是错误（spec §4.2）。
 */
export function validateHertzSection(
  doc: unknown,
  opts: { appId?: string; supportedContract?: number } = {},
): ManifestIssue[] {
  if (!isRecord(doc)) {
    return [
      {
        code: 'manifest_not_object',
        path: '',
        message: 'manifest 顶层必须是键值表',
        appId: opts.appId,
      },
    ]
  }
  if (!('hertz' in doc)) return []

  const appId = opts.appId ?? (typeof doc.name === 'string' ? doc.name : undefined)
  const raw = doc.hertz
  if (!isRecord(raw)) {
    return [
      { code: 'hertz_not_table', path: 'hertz', message: '[hertz] 必须是表（table）', appId },
    ]
  }

  const issues: ManifestIssue[] = []
  const negotiation = negotiateContract(raw.contract, opts.supportedContract)
  if (!negotiation.compatible) {
    issues.push({
      code: negotiation.reason === 'contract_missing' ? 'contract_missing' : 'contract_newer',
      path: 'hertz.contract',
      message:
        negotiation.reason === 'contract_missing'
          ? '[hertz].contract 必填，且必须是从 1 开始的整数'
          : `[hertz].contract=${negotiation.contract} 高于本平台支持的版本，无法保证读得懂`,
      appId,
    })
  }

  const declared = raw.capabilities
  const capabilities: string[] = []
  if (declared !== undefined) {
    if (!Array.isArray(declared) || declared.some((c) => typeof c !== 'string')) {
      issues.push({
        code: 'capabilities_not_array',
        path: 'hertz.capabilities',
        message: 'capabilities 必须是字符串数组',
        appId,
      })
    } else {
      declared.forEach((value: string, i: number) => {
        capabilities.push(value)
        if (capabilities.indexOf(value) !== i) {
          issues.push({
            code: 'capability_duplicated',
            path: `hertz.capabilities[${i}]`,
            message: `能力 ${value} 重复声明`,
            appId,
            capabilityId: value,
          })
          return
        }
        if (!isCapabilityId(value)) {
          issues.push({
            code: 'capability_unknown',
            path: `hertz.capabilities[${i}]`,
            message: `能力 ${value} 不在平台词汇表内（当前接受：${ACCEPTED_CAPABILITY_IDS.join(', ')}）`,
            appId,
            capabilityId: value,
          })
          return
        }
        if (!(value in CAPABILITIES)) {
          issues.push({
            code: 'capability_not_accepted',
            path: `hertz.capabilities[${i}]`,
            message: `能力 ${value} 是预留项，平台尚未接受——别声明还做不到的事`,
            appId,
            capabilityId: value,
          })
        }
      })
    }
  }

  const entry = raw.entry
  if (entry !== undefined) {
    if (typeof entry !== 'string' || !entry.startsWith('/')) {
      issues.push({
        code: 'entry_invalid',
        path: 'hertz.entry',
        message: 'entry 必须是应用内绝对路径（以 / 开头）',
        appId,
      })
    }
  }
  for (const capability of capabilities) {
    if (isCapabilityId(capability) && CAPABILITIES[capability]?.requiresEntry && entry === undefined) {
      issues.push({
        code: 'entry_required',
        path: 'hertz.entry',
        message: `声明了 ${capability} 就必须给 entry——没有入口的深链无处可去`,
        appId,
        capabilityId: capability,
      })
    }
  }

  return issues
}

/**
 * 把 `[hertz]` 段读成结构化对象（**不校验**）。
 *
 * 读与判分开，是因为调用方要的东西不同：注册表先判（拒绝坏清单），再看（转发给 Hub）；
 * 应用的自检只看结果。混在一起会让「读」带上「判」的副作用，谁也说不清失败是谁的。
 */
export function readHertzSection(doc: unknown): HertzSection | null {
  if (!isRecord(doc) || !isRecord(doc.hertz)) return null
  const raw = doc.hertz
  if (typeof raw.contract !== 'number') return null
  return {
    contract: raw.contract,
    ...(typeof raw.entry === 'string' ? { entry: raw.entry } : {}),
    capabilities: Array.isArray(raw.capabilities)
      ? raw.capabilities.filter((c): c is CapabilityId => typeof c === 'string')
      : [],
  }
}

export interface ManifestValidation {
  readonly ok: boolean
  readonly issues: readonly ManifestIssue[]
  /** 无 `[hertz]` 段时为空：这是合法状态，不是「解析失败」。 */
  readonly section: HertzSection | null
  /** 无 `[hertz]` 段时为 null——调用方据此区分「平台增强」与「仅登记」。 */
  readonly negotiation: Negotiation | null
}

/**
 * 全量校验：基础字段 + `[hertz]`。应用用它在自己的测试里证明「接得上」。
 *
 * 注意它**不**做宿主机相关的检查（open/start/url 是否存在），那些属于注册表的职责——
 * 同一个 manifest 在不同的机器上可能有不同的可执行体。
 */
export function validateManifest(
  doc: unknown,
  opts: { supportedContract?: number } = {},
): ManifestValidation {
  if (!isRecord(doc)) {
    return {
      ok: false,
      issues: [
        { code: 'manifest_not_object', path: '', message: 'manifest 顶层必须是键值表' },
      ],
      section: null,
      negotiation: null,
    }
  }

  const issues: ManifestIssue[] = []
  const appId = typeof doc.name === 'string' ? doc.name : undefined
  if (appId === undefined) {
    issues.push({ code: 'app_id_missing', path: 'name', message: 'name 必填（机器 ID）' })
  } else if (!APP_ID_PATTERN.test(appId)) {
    issues.push({
      code: 'app_id_invalid',
      path: 'name',
      message: 'name 只能是小写字母/数字/连字符，如 "axiforge"',
      appId,
    })
  }
  if (typeof doc.type !== 'string' || !APP_TYPES.includes(doc.type as AppType)) {
    issues.push({
      code: 'app_type_invalid',
      path: 'type',
      message: `type 必须是 ${APP_TYPES.join(' / ')} 之一`,
      appId,
    })
  }

  issues.push(...validateHertzSection(doc, { appId, supportedContract: opts.supportedContract }))
  if (issues.length > 0) {
    return { ok: false, issues, section: null, negotiation: null }
  }

  const section = readHertzSection(doc)

  return {
    ok: true,
    issues: [],
    section,
    negotiation: section
      ? negotiateContract(section.contract, opts.supportedContract)
      : null,
  }
}

/** 从一份已解析的 manifest 取出应用自述；缺基础字段时返回 null（不抛）。 */
export function descriptorFromManifest(doc: unknown): AppDescriptor | null {
  const result = validateManifest(doc)
  if (!result.ok) return null
  const record = doc as Record<string, unknown>
  return {
    id: record.name as string,
    title: typeof record.title === 'string' ? record.title : (record.name as string),
    type: record.type as AppType,
    contract: result.section?.contract ?? 0,
    ...(result.section?.entry ? { entry: result.section.entry } : {}),
    capabilities: result.section?.capabilities ?? [],
  }
}
