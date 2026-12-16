/**
 * 共享能力 `ai-text` v1 的客户端契约判据（M3，D-239）。
 *
 * 夹具 `fixtures/platform/ai-text-examples.json` 同时被 Hertz 的 pytest 读：
 * 服务端适配器必须产出这些形状，SDK 的纯解析器必须逐字把它们收敛回四态结果。
 * 五类故障的 `(status, reason)` 必须互不相同——糊成一个 boolean 这条就红。
 */

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import {
  AI_TEXT_CAPABILITY,
  AI_TEXT_CONTRACT,
  AI_TEXT_REASONS,
  CAPABILITIES,
  parseAiTextResponse,
  type CapabilityResult,
} from '../src/index'

const FIXTURE_PATH = fileURLToPath(
  new URL('../../../fixtures/platform/ai-text-examples.json', import.meta.url),
)
const fixture = JSON.parse(readFileSync(FIXTURE_PATH, 'utf8')) as {
  capability: string
  contract: number
  request: {
    contract: number
    messages: Array<{ role: string; content: string }>
    temperature: number
    max_tokens: number
  }
  responses: Record<string, Record<string, unknown>>
}

describe('ai-text 契约与 SDK 词汇表', () => {
  it('SDK 接受 ai-text，且契约版本与能力表、夹具三处一致', () => {
    expect(AI_TEXT_CAPABILITY).toBe('ai-text')
    expect(CAPABILITIES[AI_TEXT_CAPABILITY]?.version).toBe(AI_TEXT_CONTRACT)
    expect(fixture.capability).toBe(AI_TEXT_CAPABILITY)
    expect(fixture.contract).toBe(AI_TEXT_CONTRACT)
    expect(fixture.request.contract).toBe(AI_TEXT_CONTRACT)
  })

  it('夹具里的每个服务端 reason 都在 SDK 常量表里', () => {
    const serverReasons = Object.values(AI_TEXT_REASONS).filter(
      (r) => r !== AI_TEXT_REASONS.malformedResponse && r !== AI_TEXT_REASONS.unreachable,
    )
    for (const [name, response] of Object.entries(fixture.responses)) {
      if (typeof response.reason !== 'string') continue
      expect(serverReasons, name).toContain(response.reason)
    }
  })
})

describe('parseAiTextResponse', () => {
  it('ok：value 的 text/provider/model 原样保留', () => {
    const parsed = parseAiTextResponse(fixture.responses.ok)

    expect(parsed).toEqual({
      status: 'ok',
      value: {
        text: 'JSON 是一种用键值对和数组表达结构化数据的文本格式。',
        provider: 'deepseek',
        model: 'deepseek-chat',
      },
    })
  })

  it('五类故障各自的 status/reason 都不混在一起', () => {
    const names = [
      'not_configured',
      'timeout',
      'credential_rejected',
      'contract_incompatible',
      'execution_failed',
    ]
    const pairs = new Set<string>()
    for (const name of names) {
      const expected = fixture.responses[name]
      const parsed = parseAiTextResponse(expected)
      expect(parsed.status, name).toBe(expected.status)
      if (parsed.status === 'error' || parsed.status === 'unavailable') {
        expect(parsed.reason, name).toBe(expected.reason)
        pairs.add(`${parsed.status}:${parsed.reason}`)
      }
    }
    expect(pairs.size).toBe(names.length)
  })

  it('未配置是 unavailable，不是空结果或 error', () => {
    const parsed = parseAiTextResponse(fixture.responses.not_configured)

    expect(parsed.status).toBe('unavailable')
    expect('value' in parsed).toBe(false)
  })

  it('未来新增的 reason 原样保留（旧客户端不把它吞成通用失败）', () => {
    const parsed = parseAiTextResponse({
      status: 'error',
      reason: 'ai_text_quota_exceeded',
      detail: 'quota',
    })

    expect(parsed).toEqual({
      status: 'error',
      reason: 'ai_text_quota_exceeded',
      detail: 'quota',
    })
  })

  it('degraded 保留 value 与 reason', () => {
    const parsed = parseAiTextResponse({
      status: 'degraded',
      value: { text: 'partial' },
      reason: 'ai_text_truncated',
    })

    expect(parsed).toEqual({
      status: 'degraded',
      value: { text: 'partial' },
      reason: 'ai_text_truncated',
    })
  })

  it.each([
    ['null', null],
    ['数字', 1],
    ['数组', []],
    ['没有 status', {}],
    ['ok 没有 value', { status: 'ok' }],
    ['ok 的 text 不是字符串', { status: 'ok', value: { text: 42 } }],
    ['error 缺 reason', { status: 'error' }],
    ['unavailable 缺 reason', { status: 'unavailable' }],
    ['degraded 缺 reason', { status: 'degraded', value: { text: 'x' } }],
    ['未知 status', { status: 'weird' }],
  ])('形状不对不抛异常：%s → error + malformed_response', (_label, body) => {
    const parsed: CapabilityResult<{ text: string }> = parseAiTextResponse(body)

    expect(parsed.status).toBe('error')
    if (parsed.status !== 'error') return
    expect(parsed.reason).toBe(AI_TEXT_REASONS.malformedResponse)
  })
})
