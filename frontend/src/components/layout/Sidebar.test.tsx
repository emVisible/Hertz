import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { Sidebar, type NavItem } from './index'

const items: NavItem[] = [
  { to: '/dashboard', icon: 'whisper', label: '看板', group: 'produce' },
  { to: '/execution', icon: 'console', label: '执行', group: 'produce' },
  { to: '/assets', icon: 'box', label: '素材', group: 'assets' },
  { to: '/config', icon: 'config', label: '设置', group: 'system' },
]

describe('Sidebar 分组', () => {
  it('系统组（设置）单独钉在底部导航，主区只有日常页面', () => {
    render(
      <MemoryRouter>
        <Sidebar items={items} footer={<span>Hertz</span>} />
      </MemoryRouter>,
    )
    const navs = screen.getAllByRole('navigation')
    expect(navs).toHaveLength(2)
    const primary = within(navs[0])
    const system = within(navs[1])
    expect(primary.getByTitle('看板')).toBeInTheDocument()
    expect(primary.getByTitle('执行')).toBeInTheDocument()
    expect(primary.getByTitle('素材')).toBeInTheDocument()
    expect(primary.queryByTitle('设置')).toBeNull()
    expect(system.getByTitle('设置')).toBeInTheDocument()
    expect(system.queryByTitle('执行')).toBeNull()
  })
})
