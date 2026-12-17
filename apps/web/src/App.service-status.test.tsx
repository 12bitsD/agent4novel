// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import App from './App.js'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
  document.documentElement.removeAttribute('data-theme')
  window.history.replaceState(null, '', '/')
})

it('shares one config load between the header service pill and the entry page', async () => {
  window.history.replaceState(null, '', '?view=entry')
  const fetchMock = vi.fn(async (url: string) => {
    if (url === '/api/health') return Response.json({ status: 'ok' })
    if (url === '/api/config') return Response.json({ demo: true })
    throw new Error(`unexpected ${url}`)
  })
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
  try {
    await act(async () => root.render(<App />))
    expect(host.querySelector('.app-header [role="status"]')?.textContent).toContain('演示模式')
    expect(host.querySelector('.entry-page')?.textContent).toContain('演示模式')
    expect(fetchMock.mock.calls.filter(([url]) => url === '/api/config')).toHaveLength(1)
    expect(fetchMock.mock.calls.filter(([url]) => url === '/api/health')).toHaveLength(1)
  } finally {
    await act(async () => root.unmount()); host.remove()
  }
})
