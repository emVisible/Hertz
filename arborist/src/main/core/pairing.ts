import { createHash, timingSafeEqual } from 'node:crypto'
import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { ARBOR_DIR } from './config'

/**
 * 配对凭据存储（M4，D-240）。
 *
 * 对端（如 Hub）首次配对时把随机凭据发来，这里**只存哈希**（sha256），
 * 所以即使有人读到 `~/.arborist/pairings.json` 也拿不到可出示的凭据。
 * 文件 0600，目录 0700，不进 repo / 日志 / manifest（spec §5.3.3）。
 *
 * 同一 client 重复配对：
 * - 同一凭据 → 幂等成功（Hub 重装/重发不会卡住）；
 * - 不同凭据 → `conflict`（不让别的本地进程随手覆盖已配对的 Hub）。
 */
export const PAIRINGS_PATH = join(ARBOR_DIR, 'pairings.json')

export const CLIENT_RE = /^[a-z0-9][a-z0-9-]*$/
export const CREDENTIAL_RE = /^[A-Za-z0-9_-]{32,256}$/

interface PairRecord {
  hash: string
  createdAt: string
}

interface PairFile {
  version: 1
  clients: Record<string, PairRecord>
}

const sha256 = (value: string): string => createHash('sha256').update(value).digest('hex')

export class PairingStore {
  constructor(private readonly file: string = PAIRINGS_PATH) {}

  private load(): PairFile {
    try {
      if (!existsSync(this.file)) return { version: 1, clients: {} }
      const raw = JSON.parse(readFileSync(this.file, 'utf8')) as unknown
      if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) {
        return { version: 1, clients: {} }
      }
      const clients = (raw as { clients?: unknown }).clients
      if (typeof clients !== 'object' || clients === null || Array.isArray(clients)) {
        return { version: 1, clients: {} }
      }
      const clean: Record<string, PairRecord> = {}
      for (const [client, rec] of Object.entries(clients as Record<string, unknown>)) {
        if (
          typeof rec === 'object' &&
          rec !== null &&
          typeof (rec as PairRecord).hash === 'string' &&
          typeof (rec as PairRecord).createdAt === 'string'
        ) {
          clean[client] = rec as PairRecord
        }
      }
      return { version: 1, clients: clean }
    } catch {
      // 损坏/不可读 → 当未配对（fail closed），不猜。
      return { version: 1, clients: {} }
    }
  }

  private save(data: PairFile): void {
    const dir = dirname(this.file)
    mkdirSync(dir, { recursive: true, mode: 0o700 })
    const tmp = `${this.file}.${process.pid}.${Date.now()}.tmp`
    writeFileSync(tmp, `${JSON.stringify(data, null, 2)}\n`, { mode: 0o600 })
    chmodSync(tmp, 0o600)
    renameSync(tmp, this.file)
    chmodSync(this.file, 0o600)
  }

  pair(client: unknown, credential: unknown): 'ok' | 'conflict' | 'invalid' {
    if (typeof client !== 'string' || typeof credential !== 'string') return 'invalid'
    if (!CLIENT_RE.test(client) || !CREDENTIAL_RE.test(credential)) return 'invalid'
    const data = this.load()
    const existing = data.clients[client]
    const hash = sha256(credential)
    if (existing && existing.hash !== hash) return 'conflict'
    if (!existing) {
      data.clients[client] = { hash, createdAt: new Date().toISOString() }
      this.save(data)
    }
    return 'ok'
  }

  verify(client: unknown, credential: unknown): boolean {
    if (typeof client !== 'string' || typeof credential !== 'string') return false
    if (!CLIENT_RE.test(client) || !CREDENTIAL_RE.test(credential)) return false
    const record = this.load().clients[client]
    if (!record) return false
    const expected = Buffer.from(record.hash, 'hex')
    const actual = Buffer.from(sha256(credential), 'hex')
    return expected.length === actual.length && timingSafeEqual(expected, actual)
  }

  unpair(client: unknown, credential: unknown): boolean {
    if (typeof client !== 'string' || typeof credential !== 'string') return false
    if (!this.verify(client, credential)) return false
    const data = this.load()
    delete data.clients[client]
    this.save(data)
    return true
  }

  has(client: string): boolean {
    return Boolean(this.load().clients[client])
  }
}
