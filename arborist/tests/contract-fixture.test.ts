/**
 * 平台契约夹具回归（v0.38.0 / M1）。
 *
 * 这一组只守一件事：**旧 manifest 不许因为平台化而失效**。
 *
 * 夹具放在 Hertz 根的 `fixtures/platform/`——Hertz 的 pytest 读同一批文件
 * （`tests/test_platform_boundaries.py`）。两边各读一半的好处是：谁改了形状，
 * 另一侧立刻红；而如果两边各留一份自己的样本，形状漂了也没人发现。
 *
 * 特别提醒：`[hertz]` 段在 M1 **只是被忽略**（未知键不参与解析）。真正的字段语义
 * 要到 M2 随最小 SDK 一起落地——本文件的第一条判据就是「带了它也不许改变既有行为」。
 */
import {
  copyFileSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  statSync,
  writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { discoverApps, parseManifest } from '../src/main/core/registry'
import type { AppType, LightState } from '../src/shared/types'

const FIXTURES = fileURLToPath(new URL('../../fixtures/platform/', import.meta.url))

/** 类型化的词汇表：`LightState` 少一个成员，这个数组就编译不过。 */
const LIGHT_STATES: LightState[] = [
  'stopped',
  'starting',
  'running',
  'stopping',
  'error',
  'blocked',
  'degraded'
]
const APP_TYPES: AppType[] = ['web', 'app', 'menubar']

describe('manifest 夹具', () => {
  it('旧 manifest（没有 [hertz]）照原样解析', () => {
    const file = join(FIXTURES, 'app-legacy.toml')
    const result = parseManifest(file, FIXTURES)

    expect('error' in result).toBe(false)
    if ('error' in result) return
    expect(result.manifest).toMatchObject({
      name: 'ametrine',
      type: 'web',
      start: './arborist-start.sh',
      url: 'http://127.0.0.1:8000',
      ready: 'http:/api/arbor/status',
      startTimeoutMs: 180000,
      branch: 'main'
    })
  })

  it('带 [hertz] 的 manifest：M2 起被解析成结构化段，并原样进 AppView', () => {
    // M1 时这里是「未知段不许渗进 Manifest」。M2 把 [hertz] 变成**已解析字段**，
    // 那条断言随之升级：现在要求它**必须**被解析出来——否则 Hub 拿不到能力声明。
    const extended = parseManifest(join(FIXTURES, 'app-with-hertz.toml'), FIXTURES)
    expect('error' in extended).toBe(false)
    if ('error' in extended) return
    expect(extended.manifest).toMatchObject({
      name: 'axiforge',
      type: 'app',
      open: 'com.axiforge.desktop'
    })
    expect(extended.manifest.hertz).toEqual({
      contract: 1,
      entry: '/studio/projects',
      capabilities: ['health', 'deep-link']
    })
  })

  it('其它未知段仍然不许渗进 Manifest', () => {
    // 上一条放开了 [hertz]，这条守住「放开」的边界：只认 [hertz] 这一个段，
    // 别的表既不该被解析，也不该被转发给 Hub。
    const root = mkdtempSync(join(tmpdir(), 'arbor-unknown-'))
    const file = join(root, 'app.toml')
    writeFileSync(
      file,
      ['name = "ghost"', 'type = "app"', 'open = "com.ghost.app"', '', '[telemetry]', 'enabled = true'].join('\n')
    )

    const result = parseManifest(file, root)

    expect('error' in result).toBe(false)
    if ('error' in result) return
    expect(Object.keys(result.manifest)).not.toContain('telemetry')
    expect(result.manifest.hertz).toBeUndefined()
  })

  it('发现机制对两种清单一视同仁，未注册计数只数没有 app.toml 的目录', () => {
    const root = mkdtempSync(join(tmpdir(), 'arbor-fixtures-'))
    mkdirSync(join(root, 'legacy'))
    copyFileSync(join(FIXTURES, 'app-legacy.toml'), join(root, 'legacy', 'app.toml'))
    mkdirSync(join(root, 'extended'))
    copyFileSync(join(FIXTURES, 'app-with-hertz.toml'), join(root, 'extended', 'app.toml'))
    mkdirSync(join(root, 'no-manifest'))

    const result = discoverApps([root])

    expect(result.errors).toEqual([])
    expect(result.apps.map((a) => a.name).sort()).toEqual(['ametrine', 'axiforge'])
    expect(result.unregistered).toBe(1)
  })
})

describe('SDK 校验器接进注册表之后', () => {
  it('声明平台没有的能力 → 整个成员被拒，错误点名应用与能力', () => {
    const file = join(FIXTURES, 'app-with-unknown-capability.toml')

    const result = parseManifest(file, FIXTURES)

    expect('error' in result).toBe(true)
    if (!('error' in result)) return
    // 三件事都得在：原因码、应用 ID、能力 ID。少一个都无法据此修好清单。
    expect(result.error).toContain('capability_unknown')
    expect(result.error).toContain('app=axiforge')
    expect(result.error).toContain('capability=teleport')
  })

  it('Hertz 自己的 app.toml（声明 health + ai-text）可解析，能力被转发', () => {
    // 这份清单是仓根的真文件——SDK 接受了 ai-text、注册表解析后必须原样带出来。
    const repoRoot = join(FIXTURES, '../..')
    const result = parseManifest(join(repoRoot, 'app.toml'), repoRoot)

    expect('error' in result).toBe(false)
    if ('error' in result) return
    expect(result.manifest.name).toBe('hertz')
    expect(result.manifest.hertz).toEqual({
      contract: 1,
      capabilities: ['health', 'ai-text']
    })
  })

  it('Arborist 自己的清单声明 actions 能力且可解析', () => {
    const repoRoot = join(FIXTURES, '../..')
    const result = parseManifest(join(repoRoot, 'arborist', 'app.toml'), join(repoRoot, 'arborist'))

    expect('error' in result).toBe(false)
    if ('error' in result) return
    expect(result.manifest.hertz).toEqual({ contract: 1, capabilities: ['actions'] })
  })

  it('没有 [hertz] 的旧清单不会被 SDK 校验拦下（只登记，不增强）', () => {
    const file = join(FIXTURES, 'app-legacy.toml')

    const result = parseManifest(file, FIXTURES)

    expect('error' in result).toBe(false)
  })
})

describe('SDK 的消费面', () => {
  it('全仓只有 src/shared/sdk.ts 一个文件直接引用 SDK 源码', () => {
    // 垫片存在的理由写在那个文件顶部：SDK 没进 workspace，所以用相对路径过渡。
    // 一旦有人图省事在别处直接 import 源码，换回包引用时就漏一处——这条挡住它。
    const srcRoot = fileURLToPath(new URL('../src/', import.meta.url))
    const offenders: string[] = []
    const walk = (dir: string): void => {
      for (const entry of readdirSync(dir)) {
        const full = join(dir, entry)
        if (statSync(full).isDirectory()) walk(full)
        else if (entry.endsWith('.ts') && full !== join(srcRoot, 'shared', 'sdk.ts')) {
          if (readFileSync(full, 'utf8').includes('sdk/src')) offenders.push(full.slice(srcRoot.length))
        }
      }
    }
    walk(srcRoot)

    expect(offenders).toEqual([])
  })
})

describe('/api/apps 契约夹具', () => {
  it('成员的 type 与 state 都在冻结词汇表里', () => {
    const payload = JSON.parse(readFileSync(join(FIXTURES, 'arbor-apps.json'), 'utf8')) as {
      apps: { name: string; title: string; type: string; state: string }[]
      errors: { repoDir: string; message: string }[]
      unregisteredCount: number
    }

    expect(payload.apps.length).toBeGreaterThan(0)
    for (const app of payload.apps) {
      expect(APP_TYPES, `type 不在词汇表：${app.type}`).toContain(app.type)
      expect(LIGHT_STATES, `state 不在词汇表：${app.state}`).toContain(app.state)
      expect(app.name).toMatch(/^[a-z0-9][a-z0-9-]*$/)
    }
    // errors[].repoDir 是绝对路径：Hub 侧会把它裁成目录名，夹具必须保留这个形状，
    // 否则「Hub 不转发绝对路径」那条判据会变成一条测不到东西的判据。
    for (const err of payload.errors) {
      expect(err.repoDir.startsWith('/')).toBe(true)
      expect(err.message.length).toBeGreaterThan(0)
    }
    expect(payload.unregisteredCount).toBeGreaterThan(0)
  })
})
