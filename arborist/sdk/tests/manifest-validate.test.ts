/**
 * 校验器判据。
 *
 * 样本来自 `fixtures/platform/`——**同一批文件**也被 Arborist 的 vitest
 * （`arborist/tests/contract-fixture.test.ts`）与 Hertz 的 pytest
 * （`tests/test_platform_boundaries.py`）读。三方共享的不是「一份文档」，是同一批字节：
 * 谁改了形状，另外两侧立刻红。
 *
 * 这里刻意用 `smol-toml` 解析真 TOML，而不是在测试里手搓一个对象——
 * 手搓的对象只能证明「我的校验器能处理我造的数据」。
 */

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { parse } from 'smol-toml'
import { describe, expect, it } from 'vitest'

import {
  CAPABILITIES,
  CONTRACT_VERSION,
  describeIssues,
  negotiateContract,
  validateHertzSection,
  validateManifest,
} from '../src/index'

const FIXTURES = fileURLToPath(new URL('../../../fixtures/platform/', import.meta.url))

const loadToml = (name: string): Record<string, unknown> =>
  parse(readFileSync(FIXTURES + name, 'utf8')) as Record<string, unknown>

const codes = (doc: unknown) => validateHertzSection(doc).map((i) => i.code)

describe('共享夹具', () => {
  it('旧 manifest（没有 [hertz]）是合法状态，不是错误', () => {
    const doc = loadToml('app-legacy.toml')

    expect(validateHertzSection(doc)).toEqual([])
    const result = validateManifest(doc)
    expect(result.ok).toBe(true)
    // 关键区分：没有平台增强 ≠ 接不上。调用方据此决定「只登记」还是「增强」。
    expect(result.section).toBeNull()
    expect(result.negotiation).toBeNull()
  })

  it('带 [hertz] 的 manifest 解析出能力与入口', () => {
    const doc = loadToml('app-with-hertz.toml')

    expect(validateHertzSection(doc)).toEqual([])
    const result = validateManifest(doc)
    expect(result.ok).toBe(true)
    expect(result.section).toEqual({
      contract: 1,
      entry: '/studio/projects',
      capabilities: ['health', 'deep-link'],
    })
    expect(result.negotiation).toEqual({ compatible: true, contract: 1, note: 'exact' })
  })
})

describe('能力声明', () => {
  it('反例夹具：声明不存在的能力被拒绝，错误串点名 app 与 capability', () => {
    const doc = loadToml('app-with-unknown-capability.toml')

    const issues = validateHertzSection(doc)

    expect(issues.map((i) => i.code)).toEqual(['capability_unknown'])
    expect(issues[0].appId).toBe('axiforge')
    expect(issues[0].capabilityId).toBe('teleport')
    // 注册表把它压成一行进 errors[].message —— 那一行必须自带主语
    const line = describeIssues(issues)
    expect(line).toContain('app=axiforge')
    expect(line).toContain('capability=teleport')
  })

  it('声明平台没接受的能力 → 拒绝，且错误点名应用与能力', () => {
    const doc = { name: 'axiforge', type: 'app', hertz: { contract: 1, capabilities: ['teleport'] } }

    const issues = validateHertzSection(doc)

    expect(issues.map((i) => i.code)).toEqual(['capability_unknown'])
    expect(issues[0].appId).toBe('axiforge')
    expect(issues[0].capabilityId).toBe('teleport')
    expect(issues[0].message).toContain('teleport')
  })

  it('声明预留能力 → 用专门的原因码拒绝（不是含糊的「未知」）', () => {
    const doc = { name: 'axiforge', type: 'app', hertz: { contract: 1, capabilities: ['notify'] } }

    const issues = validateHertzSection(doc)

    expect(issues.map((i) => i.code)).toEqual(['capability_not_accepted'])
    expect(issues[0].capabilityId).toBe('notify')
  })

  it('ai-text 在 M3 被接受（声明的提供方可以写它，且带版本号）', () => {
    const doc = { name: 'hertz', type: 'app', hertz: { contract: 1, capabilities: ['ai-text'] } }

    expect(validateHertzSection(doc)).toEqual([])
    expect(CAPABILITIES['ai-text']).toMatchObject({ id: 'ai-text', version: 1, requiresEntry: false })
  })

  it('actions 在 M4 被接受（动作执行器声明它；Hub 的 allowlist 要求它）', () => {
    const doc = { name: 'arborist', type: 'menubar', hertz: { contract: 1, capabilities: ['actions'] } }

    expect(validateHertzSection(doc)).toEqual([])
    expect(CAPABILITIES['actions']).toMatchObject({ id: 'actions', version: 1, requiresEntry: false })
  })

  it('重复声明同一个能力 → 拒绝', () => {
    const doc = {
      name: 'axiforge',
      type: 'app',
      hertz: { contract: 1, capabilities: ['health', 'health'] },
    }

    expect(codes(doc)).toEqual(['capability_duplicated'])
  })

  it('capabilities 不是字符串数组 → 拒绝', () => {
    expect(codes({ name: 'a', type: 'app', hertz: { contract: 1, capabilities: 'health' } })).toEqual([
      'capabilities_not_array',
    ])
  })

  it('每个被接受的能力都有版本号——单独版本化是 spec §4.5 的要求', () => {
    for (const spec of Object.values(CAPABILITIES)) {
      expect(Number.isInteger(spec.version)).toBe(true)
      expect(spec.version).toBeGreaterThanOrEqual(1)
    }
  })
})

describe('入口', () => {
  it('声明 deep-link 却没给 entry → 拒绝（没有入口的深链无处可去）', () => {
    const doc = { name: 'axiforge', type: 'app', hertz: { contract: 1, capabilities: ['deep-link'] } }

    const issues = validateHertzSection(doc)

    expect(issues.map((i) => i.code)).toEqual(['entry_required'])
    expect(issues[0].capabilityId).toBe('deep-link')
  })

  it('entry 不是应用内绝对路径 → 拒绝', () => {
    const doc = {
      name: 'axiforge',
      type: 'app',
      hertz: { contract: 1, capabilities: ['health'], entry: 'studio/projects' },
    }

    expect(codes(doc)).toEqual(['entry_invalid'])
  })
})

describe('契约版本协商', () => {
  it('相等 → 可读', () => {
    expect(negotiateContract(CONTRACT_VERSION)).toEqual({
      compatible: true,
      contract: CONTRACT_VERSION,
      note: 'exact',
    })
  })

  it('更旧 → 仍然可读（契约只做增量变更，旧应用不必跟着升级）', () => {
    // 当前 CONTRACT_VERSION=1，还没有「更旧」的真实版本——用「平台到 2、应用写 1」
    // 这个未来场景验规则：那时 v1 的应用不该被迫升级。
    expect(negotiateContract(1, 2)).toEqual({ compatible: true, contract: 1, note: 'older' })
    // 反向佐证：contract 从 1 开始，0 不是「旧版本」而是「没写对」。
    expect(negotiateContract(0)).toMatchObject({ compatible: false, reason: 'contract_missing' })
  })

  it('更新 → 拒绝：未来字段的含义我们不知道', () => {
    const doc = {
      name: 'axiforge',
      type: 'app',
      hertz: { contract: CONTRACT_VERSION + 1, capabilities: [] },
    }

    const issues = validateHertzSection(doc)

    expect(issues.map((i) => i.code)).toEqual(['contract_newer'])
    expect(issues[0].appId).toBe('axiforge')
  })

  it('缺 contract / 不是整数 → 拒绝', () => {
    expect(codes({ name: 'a', type: 'app', hertz: { capabilities: [] } })).toEqual([
      'contract_missing',
    ])
    expect(codes({ name: 'a', type: 'app', hertz: { contract: '1', capabilities: [] } })).toEqual([
      'contract_missing',
    ])
  })

  it('[hertz] 不是表 → 拒绝', () => {
    expect(codes({ name: 'a', type: 'app', hertz: 1 })).toEqual(['hertz_not_table'])
  })
})

describe('基础字段', () => {
  it('name 不合规 / type 不认识 → 拒绝', () => {
    expect(validateManifest({ name: 'Axi Forge', type: 'app' }).issues.map((i) => i.code)).toEqual([
      'app_id_invalid',
    ])
    expect(validateManifest({ name: 'axiforge', type: 'plugin' }).issues.map((i) => i.code)).toEqual([
      'app_type_invalid',
    ])
  })

  it('不是对象也能给出结论，而不是抛异常', () => {
    expect(validateManifest(null).ok).toBe(false)
    expect(validateHertzSection('x').map((i) => i.code)).toEqual(['manifest_not_object'])
  })
})
