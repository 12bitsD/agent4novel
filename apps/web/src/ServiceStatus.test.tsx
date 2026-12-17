// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ServiceStatusPill, ServiceStatusProvider, useServiceStatus } from './ServiceStatus.js'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

function mockEndpoints(options: { demo?: boolean; failHealth?: () => boolean } = {}) {
  return vi.fn(async (url: string) => {
    if (url === '/api/health') {
      if (options.failHealth?.()) throw new TypeError('fetch failed')
      return Response.json({ status: 'ok' })
    }
    if (url === '/api/config') return Response.json({ demo: options.demo ?? false })
    throw new Error(`unexpected url: ${url}`)
  })
}

function Probe({ onFailure }: { onFailure?: () => void }) {
  const { reportFailure } = useServiceStatus()
  return <button type="button" onClick={() => { reportFailure(); onFailure?.() }}>模拟请求失败</button>
}

describe('ServiceStatus', () => {
  it('shows live local service status after a single mount check without polling', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    vi.useFakeTimers()
    const fetcher = mockEndpoints({ demo: false })
    vi.stubGlobal('fetch', fetcher)
    const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
    try {
      await act(async () => { root.render(<ServiceStatusProvider><ServiceStatusPill /><span>内容</span></ServiceStatusProvider>); await vi.advanceTimersByTimeAsync(0) })
      expect(host.querySelector('[role="status"]')?.textContent).toContain('本地服务正常')
      const mountCalls = fetcher.mock.calls.length
      await act(async () => { await vi.advanceTimersByTimeAsync(120_000) })
      expect(fetcher.mock.calls.length).toBe(mountCalls)
    } finally {
      await act(async () => root.unmount()); host.remove()
    }
  })

  it('shows demo mode honestly when no model credential is configured', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    vi.stubGlobal('fetch', mockEndpoints({ demo: true }))
    const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
    try {
      await act(async () => root.render(<ServiceStatusProvider><ServiceStatusPill /><span>内容</span></ServiceStatusProvider>))
      const pill = host.querySelector('[role="status"]')
      expect(pill?.textContent).toContain('演示模式')
      expect(pill?.getAttribute('data-service-state')).toBe('demo')
    } finally {
      await act(async () => root.unmount()); host.remove()
    }
  })

  it('marks the service unreachable on failure and recovers via explicit reconnect', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    let offline = true
    vi.stubGlobal('fetch', mockEndpoints({ demo: false, failHealth: () => offline }))
    const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
    try {
      await act(async () => root.render(<ServiceStatusProvider><ServiceStatusPill /><span>内容</span></ServiceStatusProvider>))
      expect(host.querySelector('[role="status"]')?.getAttribute('data-service-state')).toBe('offline')
      offline = false
      const reconnect = Array.from(host.querySelectorAll('button')).find(button => button.textContent === '重新连接')!
      await act(async () => reconnect.click())
      expect(host.querySelector('[role="status"]')?.getAttribute('data-service-state')).toBe('live')
      expect(host.querySelector('[role="status"]')?.textContent).toContain('本地服务正常')
    } finally {
      await act(async () => root.unmount()); host.remove()
    }
  })

  it('surfaces downstream request failures through reportFailure without remounting children', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    vi.stubGlobal('fetch', mockEndpoints({ demo: false }))
    const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
    try {
      await act(async () => root.render(<ServiceStatusProvider><ServiceStatusPill /><Probe /></ServiceStatusProvider>))
      expect(host.querySelector('[role="status"]')?.getAttribute('data-service-state')).toBe('live')
      await act(async () => (host.querySelector('button')!).click())
      expect(host.querySelector('[role="status"]')?.getAttribute('data-service-state')).toBe('offline')
      expect(host.textContent).toContain('模拟请求失败')
    } finally {
      await act(async () => root.unmount()); host.remove()
    }
  })
})
