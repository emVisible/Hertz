/** 平台 Hub 页的接缝测试（v0.38.0 / M1）。
 *
 * 这一页的全部价值在**三种状态说得清**：能读到 / 读到一部分 / 读不到。
 * 所以判据只围绕这三件事，加上「打开」这条唯一写动作真的发出去了：
 *
 * ① 不可达时页面必须说「不可用 + 为什么」，而且**不许**渲染成空列表
 *    （空列表会被读成「你没有别的应用」，那是把故障说成正常）；
 * ② 降级时保留能解析的部分，并把解析失败的成员点出来；
 * ③ 打开失败不许静默——要能看到是哪一类失败。
 */

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useToastStore } from '../../components/ui'

vi.mock('react-i18next', async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>()
  return {
    ...actual,
    useTranslation: () => ({
      // 缺键时 i18next 的行为就是回 defaultValue，然后才是键名——替身照此实现，
      // 这样「未登记的 reason 码原样显示」这条才测的是页面而不是替身。
      t: (key: string, opts?: { defaultValue?: string }) => opts?.defaultValue ?? key,
    }),
  }
})

const calls: { open: string[][]; pair: string[][] } = { open: [], pair: [] }
let appsResult: unknown = { status: 'ok', value: {} }
let pairingsResult: unknown = {
  status: 'ok',
  value: { items: [{ app: 'arborist', paired: false, paired_at: null }] },
}

vi.mock('../../api/hub', () => ({
  hubApi: {
    apps: () => Promise.resolve(appsResult),
    pairings: () => Promise.resolve(pairingsResult),
    pair: (app: string) => {
      calls.pair.push(['pair', app])
      return Promise.resolve({ status: 'ok', value: { app, paired: true } })
    },
    unpair: (app: string) => {
      calls.pair.push(['unpair', app])
      return Promise.resolve({ status: 'ok', value: { app, paired: false } })
    },
    open: (name: string) => {
      calls.open.push([name])
      return Promise.resolve({ status: 'ok', value: { app: name, action: 'open' } })
    },
  },
}))

import { HubPage } from './HubPage'
import { hubApi } from '../../api/hub'

const snapshot = {
  contract: 1,
  source: { name: 'arborist', base_url: 'http://127.0.0.1:8790' },
  apps: [
    {
      name: 'ametrine',
      title: 'Ametrine',
      type: 'web',
      state: 'running',
      url: 'http://127.0.0.1:8000',
      line: '3 docs indexed',
      is_self: false,
      capabilities: ['health', 'deep-link', 'notify'],
      entry: '/chat',
    },
    {
      name: 'hertz',
      title: 'Hertz',
      type: 'app',
      state: 'running',
      url: null,
      line: 'v0.39.0',
      is_self: true,
      capabilities: ['health', 'ai-text'],
      entry: null,
    },
    {
      name: 'thistelles',
      title: 'Thistelles',
      type: 'menubar',
      state: 'stopped',
      url: null,
      line: null,
      is_self: false,
      capabilities: [],
      entry: null,
    },
  ],
  manifest_errors: [],
  unregistered_count: 5,
  totals: { apps: 3, running: 2 },
}

const wrapper = ({ children }: { children: ReactNode }) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>
}

beforeEach(() => {
  calls.open.length = 0
  calls.pair.length = 0
  useToastStore.setState({ toasts: [] })
  appsResult = { status: 'ok', value: snapshot }
  pairingsResult = {
    status: 'ok',
    value: { items: [{ app: 'arborist', paired: false, paired_at: null }] },
  }
})

describe('平台 Hub 的三态', () => {
  it('读到快照：成员、状态与统计都来自后端同一份数据', async () => {
    render(<HubPage />, { wrapper })

    expect(await screen.findByText('Ametrine')).toBeInTheDocument()
    expect(screen.getByTestId('hub-app-thistelles')).toBeInTheDocument()
    // 数字只认 totals，不数 DOM 行（行数会因过滤/分页变化，totals 是后端的真数）
    expect(screen.getByText('3')).toBeInTheDocument()
    expect(screen.getByText('5')).toBeInTheDocument() // 未注册目录
  })

  it('声明了 [hertz] 的成员显示能力徽标，多出来的折成 +N', async () => {
    render(<HubPage />, { wrapper })

    await screen.findByText('Ametrine')
    // 按行收窄：hertz 自己现在也声明了 health（M3），全局 getByText 会命中两处
    const ametrine = within(screen.getByTestId('hub-app-ametrine'))
    // 替身没有翻译表，徽标文本回落到 defaultValue=能力 ID —— 判据要的正是「哪个能力出现了」
    expect(ametrine.getByText('health')).toBeInTheDocument()
    expect(ametrine.getByText('deep-link')).toBeInTheDocument()
    // 三个能力只显示前两个（它是提示，不是清单）
    expect(ametrine.queryByText('notify')).toBeNull()
    expect(ametrine.getByText('+1')).toBeInTheDocument()
    // Hertz 自己声明的能力同样显示（替身译文回落到能力 ID）
    expect(screen.getByTestId('hub-app-hertz').textContent).toContain('ai-text')
    // 没有 [hertz] 段的成员不显示任何徽标（不伪造默认能力）
    expect(screen.getByTestId('hub-app-thistelles').textContent).not.toContain('health')
  })

  it('当前应用只标出来，不给「打开」按钮（点自己打开自己没有意义）', async () => {
    render(<HubPage />, { wrapper })

    expect(await screen.findByText('hub.self')).toBeInTheDocument()
    expect(screen.queryByTestId('hub-open-hertz')).toBeNull()
    expect(screen.getByTestId('hub-open-ametrine')).toBeInTheDocument()
  })

  it('Arborist 不可达：说明原因并声明内容功能不受影响，而不是渲染空列表', async () => {
    appsResult = {
      status: 'unavailable',
      reason: 'arborist_unreachable',
      detail: 'ConnectError',
    }
    render(<HubPage />, { wrapper })

    expect(await screen.findByText('hub.unavailableTitle')).toBeInTheDocument()
    // reason 码原样可见（替身没有翻译表，回落到 defaultValue=码本身）——
    // 判据要的正是「码亮出来了」，而不是「某句译文出现了」。
    expect(screen.getByText(/arborist_unreachable/)).toBeInTheDocument()
    expect(screen.getByText('hub.unavailableHint')).toBeInTheDocument()
    // 关键：不是空态。空态说的是「你没有应用」，而这里的事实是「读不到」。
    expect(screen.queryByTestId('hub-app-ametrine')).toBeNull()
    expect(screen.queryByText('hub.emptyTitle')).toBeNull()
  })

  it('未登记的 reason 码原样显示，不渲染成空白', async () => {
    appsResult = { status: 'error', reason: 'something_new' }
    render(<HubPage />, { wrapper })

    expect(await screen.findByText(/something_new/)).toBeInTheDocument()
  })

  it('降级：保留可解析成员，并把解析失败的清单点名', async () => {
    appsResult = {
      status: 'degraded',
      reason: 'arborist_partial',
      detail: '1 个成员状态无法解析',
      value: {
        ...snapshot,
        manifest_errors: [{ app: 'Broken', message: 'TOML 语法错误' }],
      },
    }
    render(<HubPage />, { wrapper })

    expect(await screen.findByTestId('hub-degraded')).toBeInTheDocument()
    expect(screen.getByTestId('hub-manifest-errors')).toHaveTextContent('Broken')
    expect(screen.getByTestId('hub-app-ametrine')).toBeInTheDocument()
  })

  it('空注册表才走空态', async () => {
    appsResult = {
      status: 'ok',
      value: { ...snapshot, apps: [], totals: { apps: 0, running: 0 } },
    }
    render(<HubPage />, { wrapper })

    expect(await screen.findByText('hub.emptyTitle')).toBeInTheDocument()
  })

  it('「打开」把成员 ID 发给后端派发', async () => {
    render(<HubPage />, { wrapper })

    fireEvent.click(await screen.findByTestId('hub-open-ametrine'))

    await waitFor(() => expect(calls.open).toEqual([['ametrine']]))
  })
})

describe('打开失败要看得见', () => {
  it('派发返回 error 时按 reason 码提示，不吞掉', async () => {
    render(<HubPage />, { wrapper })

    // 换一份「成员不存在」的派发结果：不可达与不存在处置完全不同，必须区分显示。
    // 直接打桩同一个模块对象（不用 resetModules 重新 import——那是另一个实例，
    // 页面手里握的还是原对象，桩会落空而测试看起来「什么都没发生」）。
    const spy = vi
      .spyOn(hubApi, 'open')
      .mockResolvedValue({ status: 'error', reason: 'app_unknown' })

    fireEvent.click(await screen.findByTestId('hub-open-ametrine'))

    await waitFor(() => {
      const toasts = useToastStore.getState().toasts
      expect(toasts).toHaveLength(1)
      expect(toasts[0].message).toBe('app_unknown')
      expect(toasts[0].tone).toBe('error')
    })
    spy.mockRestore()
  })
})


describe('M4 写操作配对', () => {
  it('未配对时显示配对条；点配对把 arborist 发给后端', async () => {
    render(<HubPage />, { wrapper })

    expect(await screen.findByTestId('hub-pairing')).toBeInTheDocument()
    expect(screen.getByTestId('hub-pair')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('hub-pair'))

    await waitFor(() => expect(calls.pair).toEqual([['pair', 'arborist']]))
    await waitFor(() => {
      const toasts = useToastStore.getState().toasts
      expect(toasts[0].message).toBe('hub.pairing.pairedToast')
      expect(toasts[0].tone).toBe('success')
    })
  })

  it('已配对时显示撤销按钮，点撤销发 unpair', async () => {
    pairingsResult = {
      status: 'ok',
      value: { items: [{ app: 'arborist', paired: true, paired_at: '2026-12-16T03:00:00Z' }] },
    }
    render(<HubPage />, { wrapper })

    expect(await screen.findByTestId('hub-unpair')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('hub-unpair'))

    await waitFor(() => expect(calls.pair).toEqual([['unpair', 'arborist']]))
  })

  it('配对接口失败按 reason 码提示，不吞掉', async () => {
    pairingsResult = {
      status: 'ok',
      value: { items: [{ app: 'arborist', paired: false, paired_at: null }] },
    }
    const spy = vi
      .spyOn(hubApi, 'pair')
      .mockRejectedValue(new Error('request_forbidden'))
    render(<HubPage />, { wrapper })

    fireEvent.click(await screen.findByTestId('hub-pair'))

    await waitFor(() => {
      const toasts = useToastStore.getState().toasts
      expect(toasts[0].message).toBe('request_forbidden')
      expect(toasts[0].tone).toBe('error')
    })
    spy.mockRestore()
  })

  it('打开被 401 拒绝时显示 pairing_missing 原因码', async () => {
    const spy = vi
      .spyOn(hubApi, 'open')
      .mockRejectedValue(new Error('pairing_missing'))
    render(<HubPage />, { wrapper })

    fireEvent.click(await screen.findByTestId('hub-open-ametrine'))

    await waitFor(() => {
      const toasts = useToastStore.getState().toasts
      expect(toasts[0].message).toBe('pairing_missing')
      expect(toasts[0].tone).toBe('error')
    })
    spy.mockRestore()
  })
})
