import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { Sidebar, type NavItem } from './index'

const items: NavItem[] = [
  { to: '/dashboard', icon: 'whisper', label: '看板', group: 'produce' },
  { to: '/execution', icon: 'console', label: '执行', group: 'produce' },
  { to: '/plans', icon: 'plans', label: '编排', group: 'produce' },
  { to: '/assets', icon: 'box', label: '素材', group: 'assets' },
  { to: '/config', icon: 'config', label: '设置', group: 'system' },
]

describe('Sidebar 布局', () => {
  it('上方只放 3 个日常页（看板/执行/编排），且组内没有分割线', () => {
    render(
      <MemoryRouter>
        <Sidebar items={items} footer={<span>Hertz</span>} />
      </MemoryRouter>,
    )
    const [primary, secondary] = screen.getAllByRole('navigation')
    const top = within(primary)
    expect(top.getByTitle('看板')).toBeInTheDocument()
    expect(top.getByTitle('执行')).toBeInTheDocument()
    expect(top.getByTitle('编排')).toBeInTheDocument()
    expect(top.queryByTitle('素材')).toBeNull()
    expect(top.queryByTitle('设置')).toBeNull()
    expect(primary.querySelectorAll('[role="separator"]').length).toBe(0)
    expect(within(secondary).getByTitle('素材')).toBeInTheDocument()
    expect(within(secondary).getByTitle('设置')).toBeInTheDocument()
  })

  it('底部是 素材 → 一条分割线 → 设置（仅此一条线）', () => {
    render(
      <MemoryRouter>
        <Sidebar items={items} footer={<span>Hertz</span>} />
      </MemoryRouter>,
    )
    const [, secondary] = screen.getAllByRole('navigation')
    const children = Array.from(secondary.children)
    const assetsIdx = children.findIndex((el) => el.getAttribute('title') === '素材')
    const dividerIdx = children.findIndex((el) => el.getAttribute('role') === 'separator')
    const configIdx = children.findIndex((el) => el.getAttribute('title') === '设置')
    expect(assetsIdx).toBeGreaterThanOrEqual(0)
    expect(dividerIdx).toBe(assetsIdx + 1)
    expect(configIdx).toBe(dividerIdx + 1)
    expect(secondary.querySelectorAll('[role="separator"]').length).toBe(1)
  })
})
