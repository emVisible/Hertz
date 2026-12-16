import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { startApiServer, type ApiManager } from '../src/main/core/httpapi'
import { PairingStore } from '../src/main/core/pairing'
import { freePort } from './helpers'

const servers: Array<{ close(): Promise<void> }> = []
const dirs: string[] = []

afterEach(async () => {
  for (const s of servers.splice(0)) await s.close()
  for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true })
})

const CRED = 'pairing-credential-1234567890abcdef'

function freshPairing(): PairingStore {
  const dir = mkdtempSync(join(tmpdir(), 'arborist-api-pairing-'))
  dirs.push(dir)
  return new PairingStore(join(dir, 'pairings.json'))
}

function stubManager(): ApiManager & { calls: string[] } {
  const calls: string[] = []
  return {
    calls,
    list: () => ({
      apps: [
        {
          name: 'fixture-web',
          title: 'Fixture',
          type: 'web' as const,
          state: 'stopped' as const,
          url: 'http://127.0.0.1:1'
        }
      ],
      errors: []
    }),
    start: async (name: string) => {
      calls.push(`start:${name}`)
    },
    stop: async (name: string) => {
      calls.push(`stop:${name}`)
    },
    open: (name: string) => {
      calls.push(`open:${name}`)
    }
  } as ApiManager & { calls: string[] }
}

async function pairViaHttp(base: string, client = 'hertz', credential = CRED): Promise<Response> {
  return fetch(`${base}/api/pair`, {
    method: 'POST',
    headers: { 'x-arbor': '1', 'content-type': 'application/json' },
    body: JSON.stringify({ client, credential })
  })
}

function pairHeaders(client = 'hertz', credential = CRED): Record<string, string> {
  return {
    'x-arbor': '1',
    'x-pair-client': client,
    'x-pair-credential': credential
  }
}

describe('本地 HTTP API', () => {
  it('无 X-Arbor 头 403，带头 200 返回 app 列表', async () => {
    const port = await freePort()
    const api = await startApiServer(stubManager(), port, '/nonexistent.html', {
      pairing: freshPairing()
    })
    servers.push(api)
    const base = `http://127.0.0.1:${api.port}`

    const forbidden = await fetch(`${base}/api/apps`)
    expect(forbidden.status).toBe(403)

    const ok = await fetch(`${base}/api/apps`, { headers: { 'x-arbor': '1' } })
    expect(ok.status).toBe(200)
    const body = (await ok.json()) as { apps: { name: string; url?: string }[] }
    expect(body.apps[0].name).toBe('fixture-web')
    expect(body.apps[0].url).toBe('http://127.0.0.1:1')
  })

  it('写动作要配对凭据：缺失/错误 401；配对后 202；未知 app 404', async () => {
    const port = await freePort()
    const manager = stubManager()
    const api = await startApiServer(manager, port, '/nonexistent.html', {
      pairing: freshPairing()
    })
    servers.push(api)
    const base = `http://127.0.0.1:${api.port}`

    const missing = await fetch(`${base}/api/apps/fixture-web/start`, {
      method: 'POST',
      headers: { 'x-arbor': '1' }
    })
    expect(missing.status).toBe(401)

    const paired = await pairViaHttp(base)
    expect(paired.status).toBe(200)

    const wrong = await fetch(`${base}/api/apps/fixture-web/start`, {
      method: 'POST',
      headers: pairHeaders('hertz', 'wrong-credential-1234567890abcdef')
    })
    expect(wrong.status).toBe(401)
    expect(manager.calls).toEqual([])

    const res = await fetch(`${base}/api/apps/fixture-web/start`, {
      method: 'POST',
      headers: pairHeaders()
    })
    expect(res.status).toBe(202)
    expect(manager.calls).toEqual(['start:fixture-web'])

    const notFound = await fetch(`${base}/api/apps/nope/open`, {
      method: 'POST',
      headers: pairHeaders()
    })
    expect(notFound.status).toBe(404)
  })

  it('撤销配对后旧凭据立刻失效；/api/pair 防覆盖冲突', async () => {
    const port = await freePort()
    const manager = stubManager()
    const api = await startApiServer(manager, port, '/nonexistent.html', {
      pairing: freshPairing()
    })
    servers.push(api)
    const base = `http://127.0.0.1:${api.port}`

    expect((await pairViaHttp(base)).status).toBe(200)
    expect(
      (await fetch(`${base}/api/apps/fixture-web/open`, { method: 'POST', headers: pairHeaders() }))
        .status
    ).toBe(202)

    const conflict = await pairViaHttp(base, 'hertz', 'other-credential-1234567890abcdef')
    expect(conflict.status).toBe(409)

    const badUnpair = await fetch(`${base}/api/unpair`, {
      method: 'POST',
      headers: pairHeaders('hertz', 'wrong-credential-1234567890abcdef')
    })
    expect(badUnpair.status).toBe(401)

    const unpair = await fetch(`${base}/api/unpair`, {
      method: 'POST',
      headers: pairHeaders()
    })
    expect(unpair.status).toBe(200)

    const after = await fetch(`${base}/api/apps/fixture-web/open`, {
      method: 'POST',
      headers: pairHeaders()
    })
    expect(after.status).toBe(401)
    // 只读面不受影响
    expect((await fetch(`${base}/api/apps`, { headers: { 'x-arbor': '1' } })).status).toBe(200)
  })

  it('配对端点本身也要求 X-Arbor 头，并校验 body', async () => {
    const port = await freePort()
    const api = await startApiServer(stubManager(), port, '/nonexistent.html', {
      pairing: freshPairing()
    })
    servers.push(api)
    const base = `http://127.0.0.1:${api.port}`

    expect(
      (
        await fetch(`${base}/api/pair`, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ client: 'hertz', credential: CRED })
        })
      ).status
    ).toBe(403)

    expect(
      (
        await fetch(`${base}/api/pair`, {
          method: 'POST',
          headers: { 'x-arbor': '1', 'content-type': 'application/json' },
          body: JSON.stringify({ client: 'hertz', credential: 'short' })
        })
      ).status
    ).toBe(400)
  })

  it('GET / 返回门户 HTML，并把同源令牌注入占位符', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'arborist-api-'))
    dirs.push(dir)
    const html = join(dir, 'index.html')
    writeFileSync(html, "<!doctype html><p>portal</p><script>const PORTAL_TOKEN = '__ARBOR_PORTAL_TOKEN__'</script>")

    const port = await freePort()
    const api = await startApiServer(stubManager(), port, html, { pairing: freshPairing() })
    servers.push(api)

    const res = await fetch(`http://127.0.0.1:${api.port}/`)
    const text = await res.text()
    expect(res.status).toBe(200)
    expect(res.headers.get('content-type')).toContain('text/html')
    expect(text).toContain('portal')
    expect(text).not.toContain('__ARBOR_PORTAL_TOKEN__')
  })

  it('门户用注入的同源令牌可以触发写动作，空令牌不行', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'arborist-api-portal-'))
    dirs.push(dir)
    const html = join(dir, 'index.html')
    writeFileSync(html, "__ARBOR_PORTAL_TOKEN__")

    const port = await freePort()
    const manager = stubManager()
    const api = await startApiServer(manager, port, html, { pairing: freshPairing() })
    servers.push(api)
    const base = `http://127.0.0.1:${api.port}`
    const token = await (await fetch(`${base}/`)).text()
    expect(token.length).toBeGreaterThan(20)

    const ok = await fetch(`${base}/api/apps/fixture-web/open`, {
      method: 'POST',
      headers: {
        'x-arbor': '1',
        'x-pair-client': 'portal',
        'x-pair-credential': token
      }
    })
    expect(ok.status).toBe(202)
    const bad = await fetch(`${base}/api/apps/fixture-web/open`, {
      method: 'POST',
      headers: {
        'x-arbor': '1',
        'x-pair-client': 'portal',
        'x-pair-credential': 'not-the-token'
      }
    })
    expect(bad.status).toBe(401)
    expect(manager.calls).toEqual(['open:fixture-web'])
  })

  it('close 后连接拒绝', async () => {
    const port = await freePort()
    const api = await startApiServer(stubManager(), port, '/nonexistent.html', {
      pairing: freshPairing()
    })
    const base = `http://127.0.0.1:${api.port}`
    await api.close()
    await expect(fetch(`${base}/api/apps`, { headers: { 'x-arbor': '1' } })).rejects.toThrow()
  })
})
