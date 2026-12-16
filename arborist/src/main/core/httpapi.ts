import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http'
import { randomBytes } from 'node:crypto'
import { readFileSync } from 'node:fs'
import type { AppManager } from './manager'
import { PairingStore } from './pairing'

export type ApiManager = Pick<AppManager, 'list' | 'start' | 'stop' | 'open'>

export interface ApiServer {
  server: Server
  port: number
  close(): Promise<void>
}

export interface ApiOptions {
  /** 测试注入点：配对凭据存储（默认 ~/.arborist/pairings.json）。 */
  pairing?: PairingStore
}

//: 请求体上限（配对 JSON 只有 client + credential）。
const BODY_LIMIT = 4096

// 本地 API + 门户宿主：只绑 127.0.0.1。
// 所有 /api/* 要求自定义头 X-Arbor: 1——跨源页面发自定义头必须过 CORS 预检，
// 本服务永不批准预检（不带 CORS 响应头），CSRF 因此被挡死；门户与 API 同源不受影响。
//
// M4（D-240）：写动作再加一层**配对凭据**（X-Pair-Client + X-Pair-Credential）：
// 随机凭据只在首次配对时登记（/api/pair，仅本地 + X-Arbor），对端只存 hash。
// 门户是同源页面：服务器每次启动生成一把内存 token 注入 HTML，它不落盘、不对外。
export function startApiServer(
  manager: ApiManager,
  port: number,
  portalHtmlPath: string,
  options: ApiOptions = {}
): Promise<ApiServer> {
  const pairing = options.pairing ?? new PairingStore()
  const portalToken = randomBytes(24).toString('base64url')
  const server = createServer((req, res) => {
    void handle(req, res, manager, portalHtmlPath, pairing, portalToken)
  })

  return new Promise((resolve, reject) => {
    server.once('error', reject)
    server.listen(port, '127.0.0.1', () => {
      server.removeListener('error', reject)
      resolve({
        server,
        port: (server.address() as { port: number }).port,
        close: () =>
          new Promise<void>((r) => {
            server.close(() => r())
          })
      })
    })
  })
}

function readJson(req: IncomingMessage): Promise<unknown> {
  return new Promise((resolve) => {
    const chunks: Buffer[] = []
    let size = 0
    req.on('data', (chunk: Buffer) => {
      size += chunk.length
      if (size > BODY_LIMIT) {
        req.destroy()
        resolve(null)
        return
      }
      chunks.push(chunk)
    })
    req.on('end', () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString('utf8')))
      } catch {
        resolve(null)
      }
    })
    req.on('error', () => resolve(null))
  })
}

function header(req: IncomingMessage, name: string): string | undefined {
  const value = req.headers[name]
  return typeof value === 'string' ? value : undefined
}

async function handle(
  req: IncomingMessage,
  res: ServerResponse,
  manager: ApiManager,
  portalHtmlPath: string,
  pairing: PairingStore,
  portalToken: string
): Promise<void> {
  try {
    const url = new URL(req.url ?? '/', 'http://127.0.0.1')

    if (req.method === 'GET' && url.pathname === '/') {
      const html = readFileSync(portalHtmlPath, 'utf8').replaceAll(
        '__ARBOR_PORTAL_TOKEN__',
        portalToken
      )
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }).end(html)
      return
    }

    if (url.pathname.startsWith('/api/')) {
      if (req.headers['x-arbor'] !== '1') {
        res.writeHead(403).end('forbidden')
        return
      }

      if (req.method === 'GET' && url.pathname === '/api/apps') {
        res.writeHead(200, { 'content-type': 'application/json; charset=utf-8' })
        res.end(JSON.stringify(manager.list()))
        return
      }

      if (req.method === 'POST' && url.pathname === '/api/pair') {
        const body = (await readJson(req)) as { client?: unknown; credential?: unknown } | null
        if (!body || typeof body !== 'object') {
          res.writeHead(400).end('invalid body')
          return
        }
        const outcome = pairing.pair(body.client, body.credential)
        if (outcome === 'invalid') {
          res.writeHead(400).end('invalid pairing')
          return
        }
        if (outcome === 'conflict') {
          res.writeHead(409, { 'content-type': 'application/json; charset=utf-8' })
          res.end(JSON.stringify({ error: 'already_paired' }))
          return
        }
        res.writeHead(200, { 'content-type': 'application/json; charset=utf-8' })
        res.end(JSON.stringify({ ok: true }))
        return
      }

      if (req.method === 'POST' && url.pathname === '/api/unpair') {
        const client = header(req, 'x-pair-client')
        const credential = header(req, 'x-pair-credential')
        if (!pairing.unpair(client, credential)) {
          res.writeHead(401).end('unauthorized')
          return
        }
        res.writeHead(200, { 'content-type': 'application/json; charset=utf-8' })
        res.end(JSON.stringify({ ok: true }))
        return
      }

      const action = url.pathname.match(/^\/api\/apps\/([a-z0-9-]+)\/(start|stop|open)$/)
      if (req.method === 'POST' && action) {
        const pairClient = header(req, 'x-pair-client')
        const pairCredential = header(req, 'x-pair-credential')
        const isPortal = pairClient === 'portal' && pairCredential === portalToken
        if (!isPortal && !pairing.verify(pairClient, pairCredential)) {
          res.writeHead(401).end('unauthorized')
          return
        }
        const name = action[1]
        if (!manager.list().apps.some((a) => a.name === name)) {
          res.writeHead(404).end('unknown app')
          return
        }
        if (action[2] === 'start') await manager.start(name)
        else if (action[2] === 'stop') await manager.stop(name)
        else manager.open(name)
        res.writeHead(202).end()
        return
      }

      res.writeHead(404).end()
      return
    }

    res.writeHead(404).end()
  } catch {
    res.writeHead(500).end()
  }
}
