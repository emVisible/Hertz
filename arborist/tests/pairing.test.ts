import { mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { PairingStore } from '../src/main/core/pairing'

const dirs: string[] = []
afterEach(() => {
  for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true })
})

const CRED = 'pairing-credential-1234567890abcdef'

function freshStore(): { store: PairingStore; file: string } {
  const dir = mkdtempSync(join(tmpdir(), 'arborist-pairing-'))
  dirs.push(dir)
  const file = join(dir, 'pairings.json')
  return { store: new PairingStore(file), file }
}

describe('配对凭据存储', () => {
  it('首次配对后 verify 通过；文件 0600 且只有哈希没有明文凭据', () => {
    const { store, file } = freshStore()

    expect(store.pair('hertz', CRED)).toBe('ok')

    expect(store.verify('hertz', CRED)).toBe(true)
    expect(store.verify('hertz', 'wrong-credential-1234567890abcdef')).toBe(false)
    expect(store.verify('other', CRED)).toBe(false)
    expect(store.has('hertz')).toBe(true)
    const raw = readFileSync(file, 'utf8')
    expect(raw).not.toContain(CRED)
    expect(raw).toContain('"hash"')
    expect(statSync(file).mode & 0o777).toBe(0o600)
  })

  it('同一 client 同一凭据幂等；不同凭据拒绝覆盖（防别的进程蹭配对）', () => {
    const { store } = freshStore()
    store.pair('hertz', CRED)

    expect(store.pair('hertz', CRED)).toBe('ok')
    expect(store.pair('hertz', 'another-credential-1234567890abc')).toBe('conflict')
    expect(store.verify('hertz', CRED)).toBe(true)
  })

  it('非法 client / 过短凭据不接收', () => {
    const { store } = freshStore()

    expect(store.pair('Hertz!', CRED)).toBe('invalid')
    expect(store.pair('hertz', 'short')).toBe('invalid')
    expect(store.pair(42, CRED)).toBe('invalid')
    expect(store.verify('hertz', 'short')).toBe(false)
  })

  it('unpair 凭据不对时拒绝，对了才删', () => {
    const { store } = freshStore()
    store.pair('hertz', CRED)

    expect(store.unpair('hertz', 'wrong-credential-1234567890abcdef')).toBe(false)
    expect(store.verify('hertz', CRED)).toBe(true)
    expect(store.unpair('hertz', CRED)).toBe(true)
    expect(store.verify('hertz', CRED)).toBe(false)
    expect(store.has('hertz')).toBe(false)
  })

  it('文件损坏 → fail closed（当未配对，不崩）', () => {
    const { store, file } = freshStore()
    writeFileSync(file, '{not json', { mode: 0o600 })

    expect(store.verify('hertz', CRED)).toBe(false)
    expect(store.has('hertz')).toBe(false)
    expect(store.unpair('hertz', CRED)).toBe(false)
  })
})
