/** 顶级导航瘦身的结构判据（2026-12-19）：把三个顶级入口收进各自的页内视图。
 *
 * - 图文工坊 → 执行页第四 tab
 * - 画布 → 素材页第三 tab（共用入口，保留深链）
 * - 成本控制 → 设置页 cost 分区
 * 旧深链全部重定向到新家（不能点了没反应）。
 */

import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const read = (rel: string) => readFileSync(resolve(process.cwd(), 'src', rel), 'utf-8')

describe('顶级导航瘦身', () => {
  it('AppShell 顶级导航只剩 看板/执行/编排/素材/设置，旧路由都重定向', () => {
    const shell = read('components/AppShell.tsx')
    expect(shell).not.toMatch(/to: '\/mdstudio'/)
    expect(shell).not.toMatch(/to: '\/canvas'/)
    expect(shell).not.toMatch(/to: '\/cost'/)
    for (const to of ['/dashboard', '/execution', '/plans', '/assets', '/config']) {
      expect(shell).toContain(`to: '${to}'`)
    }
    expect(shell).toContain('<Route path="/mdstudio" element={<Navigate to="/execution?mode=mdstudio" replace />} />')
    expect(shell).toContain('<Route path="/canvas" element={<Navigate to="/assets?tab=canvas" replace />} />')
    expect(shell).toContain('<Route path="/cost" element={<Navigate to="/config?section=cost" replace />} />')
  })

  it('画布并入素材页第三 tab 并渲染真 CanvasPage；?tab=canvas 深链生效', () => {
    const assets = read('pages/assets/AssetsPage.tsx')
    expect(assets).toContain("import { CanvasPage } from '../canvas/CanvasPage'")
    expect(assets).toContain('<CanvasPage />')
    expect(assets).toContain("searchParams.get('tab') === 'canvas'")
    expect(assets).toContain("setSideTab('canvas')")
  })

  it('成本控制是设置分区之一，设置页真的渲染 CostPage（不是只有导航项）', () => {
    const nav = read('pages/settings/SettingsNav.tsx')
    const page = read('pages/settings/SettingsPage.tsx')
    expect(nav).toContain("{ id: 'cost'")
    expect(page).toContain('<CostPage embedded />')
  })
})
