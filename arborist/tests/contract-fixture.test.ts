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
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync } from 'node:fs'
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

  it('带 [hertz] 的 manifest 不改变既有行为（M1 只是忽略它）', () => {
    const extended = parseManifest(join(FIXTURES, 'app-with-hertz.toml'), FIXTURES)
    expect('error' in extended).toBe(false)
    if ('error' in extended) return
    expect(extended.manifest).toMatchObject({
      name: 'axiforge',
      type: 'app',
      open: 'com.axiforge.desktop'
    })
    // 未知段不许渗进 Manifest：它现在是「未来字段」，不是「已解析字段」。
    expect(Object.keys(extended.manifest)).not.toContain('hertz')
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
