/**
 * `@arborist/sdk` —— 平台契约的最小 SDK（spec §4.3）。
 *
 * 这个包的**全部内容**就是：词汇表、类型、四态结果、契约协商、manifest 校验器。
 * 它没有运行时依赖，也不该长出来：
 *
 * - 不打包业务（内容模型、叙事 IR、任何 `@hertz/*` 或 `@axiforge/*`）；
 * - 不打包桌面框架（没有 React / Electron / Tauri 的类型与运行时）；
 * - 不提供 HTTP 实现，只提供「能力客户端」的接口与错误形状——传输归应用自己选
 *   （浏览器 fetch、Tauri invoke、本地进程都行）。
 *
 * 判据在 `tests/dependency-guard.test.ts`：它读自己的 package.json 与源码 import，
 * 任何依赖或越界 import 都会红。
 */

export {
  ACCEPTED_CAPABILITY_IDS,
  ALL_CAPABILITY_IDS,
  APP_ID_PATTERN,
  CAPABILITIES,
  CAPABILITY_VOCABULARY_COMPLETE,
  CONTRACT_VERSION,
  RESERVED_CAPABILITIES,
  degraded,
  failure,
  hasValue,
  negotiateContract,
  ok,
  unavailable,
} from './contract'

export type {
  AppDescriptor,
  AppType,
  CapabilityId,
  CapabilityResult,
  CapabilitySpec,
  HertzSection,
  LightState,
  Negotiation,
} from './contract'

export {
  AI_TEXT_CAPABILITY,
  AI_TEXT_CONTRACT,
  AI_TEXT_REASONS,
  parseAiTextResponse,
} from './ai-text'
export type { AiTextMessage, AiTextRequest, AiTextRole, AiTextValue } from './ai-text'

export {
  describeIssues,
  descriptorFromManifest,
  readHertzSection,
  validateHertzSection,
  validateManifest,
} from './validate'
export type { IssueCode, ManifestIssue, ManifestValidation } from './validate'
