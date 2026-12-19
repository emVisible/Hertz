import type { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'

import { Icon, type IconName } from '../ui'

/** macOS-style traffic-light window controls (Electron frameless window). */
export function WindowControls() {
  const electron = window.electron
  if (!electron) return null
  const controls: { id: string; label: string; onClick: () => void; color: string }[] = [
    { id: 'close', label: 'Close', onClick: () => electron.close(), color: '#ff5f57' },
    { id: 'plus', label: 'Minimize', onClick: () => electron.minimize(), color: '#febc2e' },
    {
      id: 'check',
      label: 'Maximize',
      onClick: () => electron.toggleMaximize(),
      color: '#28c840',
    },
  ]
  return (
    <div className="flex items-center gap-2" aria-label="Window controls">
      {controls.map((c) => (
        <button
          key={c.id}
          type="button"
          aria-label={c.label}
          onClick={c.onClick}
          className="h-3 w-3 rounded-full border border-black/10 shadow-sm transition-transform hover:scale-110"
          style={{ background: c.color }}
        />
      ))}
    </div>
  )
}

export interface NavItem {
  to: string
  icon: IconName
  label: ReactNode
  /** 功能分组：同组相邻渲染，组间插入分隔线（不按 Windows 平铺堆叠）。 */
  group?: 'produce' | 'assets' | 'system'  // v0.8.8：create 组并入 assets（画布降频）
}

export interface SidebarProps {
  items: NavItem[]
  footer?: ReactNode
}

export function Sidebar({ items, footer }: SidebarProps) {
  // 布局（2026-12-19）：上方只放 3 个日常页；下方钉住 素材 + 一条分割线 + 设置。
  // 组内不再画多余分割线——线只留「素材 | 设置」这一条。
  const primary = items.filter((item) => item.group === 'produce')
  const assets = items.filter((item) => item.group === 'assets')
  const system = items.filter((item) => item.group === 'system')
  return (
    <aside className="flex w-16 shrink-0 flex-col items-center border-r border-border bg-surface-1 py-3">
      <nav className="flex flex-1 flex-col items-center gap-1 overflow-y-auto" aria-label="Primary">
        {primary.map((item) => (
          <NavLinkButton key={item.to} item={item} />
        ))}
      </nav>
      {(assets.length > 0 || system.length > 0) && (
        <nav className="flex flex-col items-center gap-1" aria-label="Secondary">
          {assets.map((item) => (
            <NavLinkButton key={item.to} item={item} />
          ))}
          {assets.length > 0 && system.length > 0 && (
            <div role="separator" data-testid="sidebar-divider" className="my-1 h-px w-8 bg-border" />
          )}
          {system.map((item) => (
            <NavLinkButton key={item.to} item={item} />
          ))}
        </nav>
      )}
      {footer}
    </aside>
  )
}

function NavLinkButton({ item }: { item: NavItem }) {
  return (
    <NavLink
      to={item.to}
      title={typeof item.label === 'string' ? item.label : undefined}
      className={({ isActive }) =>
        `flex h-10 w-10 items-center justify-center rounded-lg transition-[background-color,color,box-shadow] duration-150 ${
          isActive
            ? 'bg-primary/15 text-primary shadow-sm'
            : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary'
        }`
      }
    >
      <Icon name={item.icon} size={18} />
    </NavLink>
  )
}

/** Brand name shown at the bottom of the sidebar (AXIOM: brand in one place). */
export function BrandName() {
  return (
    <span className="select-none pb-1 text-[10px] font-semibold tracking-widest text-text-disabled">
      Hertz
    </span>
  )
}
