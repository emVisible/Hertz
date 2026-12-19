import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

vi.mock('react-i18next', async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>()
  return { ...actual, useTranslation: () => ({ t: (key: string) => key }) }
})
vi.mock('../../hooks/useStudioExecution', () => ({ useStudioExecution: () => ({}) }))
vi.mock('../../hooks/usePipelineExecution', () => ({ usePipelineExecution: () => ({}) }))
vi.mock('../../hooks/useModelSwitch', () => ({ useModelSwitch: () => ({}) }))
vi.mock('./StudioView', () => ({ StudioView: () => <div data-testid="studio-view" /> }))
vi.mock('./PipelineView', () => ({ PipelineView: () => <div data-testid="pipeline-view" /> }))
vi.mock('../monoline/MonolinePage', () => ({ MonolinePage: () => <div data-testid="monoline-page" /> }))
vi.mock('../mdstudio/MdStudioPage', () => ({ MdStudioPage: () => <div data-testid="mdstudio-page" /> }))

import { ExecutionPage } from './ExecutionPage'

describe('执行页子标签', () => {
  it('图文工坊是执行页第四 tab，与编排/内容流水线/文稿成片并排；mode=mdstudio 直达', () => {
    render(
      <MemoryRouter initialEntries={['/execution?mode=mdstudio']}>
        <ExecutionPage />
      </MemoryRouter>,
    )
    const tabs = screen.getAllByRole('tab')
    expect(tabs.map((el) => el.textContent)).toEqual([
      'execution.modeStudio',
      'execution.modePipeline',
      'nav.monoline',
      'nav.mdstudio',
    ])
    expect(screen.getByTestId('mdstudio-page')).toBeInTheDocument()
    expect(screen.queryByTestId('studio-view')).toBeNull()
  })

  it('点「图文工坊」tab 真的挂出 mdstudio 页（不是空壳）', () => {
    render(
      <MemoryRouter initialEntries={['/execution?mode=studio']}>
        <ExecutionPage />
      </MemoryRouter>,
    )
    fireEvent.click(screen.getByRole('tab', { name: 'nav.mdstudio' }))
    expect(screen.getByTestId('mdstudio-page')).toBeInTheDocument()
  })
})
