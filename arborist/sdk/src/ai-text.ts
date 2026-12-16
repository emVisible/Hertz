/**
 * 共享能力 `ai-text` v1 的客户端契约（M3，D-239）。
 *
 * SDK 仍然**不含传输**（不 fetch、不 invoke）：这里只有请求/响应类型与一个纯函数
 * `parseAiTextResponse`，把线格式收敛成 `CapabilityResult`。调用方自己选传输，
 * 传输层失败由调用方映射成 `unavailable('ai_text_unreachable' | 'ai_text_timeout')`。
 *
 * 服务端 reason 码与 Hertz 后端 `backend/ai/text.py` 一一对应；两侧由
 * `fixtures/platform/ai-text-examples.json` 锁在一起（test 同读这份夹具）。
 */

import { degraded, failure, ok, unavailable, type CapabilityResult } from './contract'

export const AI_TEXT_CAPABILITY = 'ai-text'

/** 能力契约版本：与 `CAPABILITIES['ai-text'].version` 同源（测试锁住相等）。 */
export const AI_TEXT_CONTRACT = 1

export type AiTextRole = 'system' | 'user' | 'assistant'

export interface AiTextMessage {
  readonly role: AiTextRole
  readonly content: string
}

export interface AiTextRequest {
  readonly contract: number
  readonly messages: readonly AiTextMessage[]
  readonly temperature?: number
  readonly max_tokens?: number
}

export interface AiTextValue {
  readonly text: string
  readonly provider?: string
  readonly model?: string
}

export const AI_TEXT_REASONS = {
  notConfigured: 'ai_text_not_configured',
  timeout: 'ai_text_timeout',
  credentialRejected: 'ai_text_credential_rejected',
  contractIncompatible: 'ai_text_contract_incompatible',
  executionFailed: 'ai_text_execution_failed',
  invalidRequest: 'ai_text_invalid_request',
  /** 客户端侧：响应不是约定的四态形状。 */
  malformedResponse: 'ai_text_malformed_response',
  /** 客户端侧：传输层失败（没连上 / 传输超时）。 */
  unreachable: 'ai_text_unreachable',
} as const

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v)

function readValue(raw: unknown): AiTextValue | null {
  if (!isRecord(raw) || typeof raw.text !== 'string') return null
  const provider = typeof raw.provider === 'string' ? raw.provider : undefined
  const model = typeof raw.model === 'string' ? raw.model : undefined
  return {
    text: raw.text,
    ...(provider === undefined ? {} : { provider }),
    ...(model === undefined ? {} : { model }),
  }
}

/**
 * 把 `POST /api/capabilities/ai-text` 的响应体收敛成四态结果。
 *
 * 规则：
 * - `ok` / `degraded` 必须有 `value.text`；
 * - `unavailable` / `error` 必须有 `reason`；
 * - 未知的 reason 码**原样保留**——未来新增 reason 不该让旧客户端把它吞成通用失败；
 * - 形状不对不抛异常，返回 `error` + `ai_text_malformed_response`。
 */
export function parseAiTextResponse(body: unknown): CapabilityResult<AiTextValue> {
  if (!isRecord(body) || typeof body.status !== 'string') {
    return failure(AI_TEXT_REASONS.malformedResponse, '响应不是带 status 的对象')
  }
  const status = body.status
  const reason = typeof body.reason === 'string' && body.reason ? body.reason : undefined
  const detail = typeof body.detail === 'string' ? body.detail : undefined

  if (status === 'ok') {
    const value = readValue(body.value)
    return value ? ok(value) : failure(AI_TEXT_REASONS.malformedResponse, 'ok 缺少 value.text')
  }
  if (status === 'degraded') {
    const value = readValue(body.value)
    if (!value || !reason) {
      return failure(AI_TEXT_REASONS.malformedResponse, 'degraded 缺少 value.text 或 reason')
    }
    return degraded(value, reason, detail)
  }
  if (status === 'unavailable') {
    if (!reason) return failure(AI_TEXT_REASONS.malformedResponse, 'unavailable 缺少 reason')
    return unavailable(reason, detail)
  }
  if (status === 'error') {
    if (!reason) return failure(AI_TEXT_REASONS.malformedResponse, 'error 缺少 reason')
    return failure(reason, detail)
  }
  return failure(AI_TEXT_REASONS.malformedResponse, `未知 status：${status}`)
}
