/**
 * SDK 的**边界**判据：它凭什么叫「最小」。
 *
 * spec §4.3 与 §7 M2 的验收是同一条：SDK 包不能依赖 React / Electron / Tauri /
 * FastAPI 或任何业务包。这条不能靠「我记得没加」——所以这里读 `package.json` 与
 * 源码 import，逐条对着白名单之外的东西报警。
 *
 * 为什么扫源码而不只看 package.json：`import type { X } from 'react'` 不会出现在
 * dependencies 里（类型导入被抹掉了），但它仍然把 SDK 的形状焊在了 React 上。
 */

import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

const ROOT = fileURLToPath(new URL('../', import.meta.url))

const readJson = (rel: string) => JSON.parse(readFileSync(join(ROOT, rel), 'utf8'))

function sourceFiles(dir = join(ROOT, 'src')): string[] {
  const out: string[] = []
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry)
    if (statSync(full).isDirectory()) out.push(...sourceFiles(full))
    else if (entry.endsWith('.ts')) out.push(full)
  }
  return out
}

/** 只认 import/export ... from '<spec>' 与裸 import '<spec>'。 */
function importSpecifiers(text: string): string[] {
  const specs: string[] = []
  for (const m of text.matchAll(/(?:^|\n)\s*(?:import|export)[^'"\n]*from\s+['"]([^'"]+)['"]/g)) {
    specs.push(m[1])
  }
  for (const m of text.matchAll(/(?:^|\n)\s*import\s+['"]([^'"]+)['"]/g)) {
    specs.push(m[1])
  }
  return specs
}

const FORBIDDEN = [
  'react',
  'react-dom',
  'electron',
  '@tauri-apps',
  'tauri',
  'fastapi',
  'express',
  'pg',
  'sqlite3',
  'better-sqlite3',
  '@hertz/',
  '@axiforge/',
]

describe('依赖面', () => {
  it('运行时依赖必须为空——SDK 装起来不该带任何东西', () => {
    const pkg = readJson('package.json')

    expect(pkg.dependencies ?? {}).toEqual({})
    expect(pkg.peerDependencies ?? {}).toEqual({})
  })

  it('源码里不出现任何越界 import（含类型导入）', () => {
    const offenders: string[] = []
    for (const file of sourceFiles()) {
      const text = readFileSync(file, 'utf8')
      const rel = file.slice(ROOT.length)
      for (const spec of importSpecifiers(text)) {
        if (!spec.startsWith('.')) offenders.push(`${rel} → ${spec}`)
        else if (FORBIDDEN.some((bad) => spec.includes(bad))) offenders.push(`${rel} → ${spec}`)
      }
    }

    expect(offenders, 'SDK 只许相对 import；出现外部包就是边界破了').toEqual([])
  })

  it('源码里没有网络/进程/存储的实现痕迹', () => {
    const banned = ['fetch(', 'XMLHttpRequest', 'child_process', 'fs.', 'localStorage', 'indexedDB']
    const hits: string[] = []
    for (const file of sourceFiles()) {
      const text = readFileSync(file, 'utf8')
      for (const needle of banned) {
        if (text.includes(needle)) hits.push(`${file.slice(ROOT.length)} → ${needle}`)
      }
    }

    // 传输归应用自己选（浏览器 fetch / Tauri invoke / 本地进程），SDK 只给接口与错误形状。
    expect(hits).toEqual([])
  })

  it('smol-toml 只在测试里用（它是测试夹具的解析器，不是 SDK 的运行时依赖）', () => {
    const src = sourceFiles().map((f) => readFileSync(f, 'utf8')).join('\n')
    expect(src).not.toContain('smol-toml')
  })
})
