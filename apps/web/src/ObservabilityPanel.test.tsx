// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import type { LlmTelemetry } from '@agent4novel/contracts'
import ObservabilityPanel from './ObservabilityPanel.js'

function call(patch: Partial<LlmTelemetry>): LlmTelemetry {
  return {
    stepId: 'caption', attemptId: 'work-1-caption-0001', model: 'kimi:kimi-k2.8-highspeed', ok: true,
    latencyMs: 800, inputTokens: 100, outputTokens: 50, promptChars: 80, promptHash: 'p', systemHash: 's',
    configRevision: 0, configFiles: [], ...patch,
  }
}

it('attributes last-step latency to that step own token usage and shows distinguishable attempt suffixes', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
  try {
    const records = [
      call({ attemptId: 'work-1-caption-aaaa0001' }),
      call({ stepId: 'creative', attemptId: 'work-1-creative-bbbb0002', latencyMs: 2500, inputTokens: 2840, outputTokens: 1360 }),
    ]
    await act(async () => root.render(<ObservabilityPanel workId="work-1" inlineTelemetry={records} />))
    const latest = host.querySelector('.observability-latest')!
    expect(latest.textContent).toContain('上一节点：创意稿 · 耗时 2.5s')
    expect(latest.textContent).toContain('2,840')
    expect(latest.textContent).toContain('1,360')
    expect(latest.textContent).not.toContain('2,940')
    expect(host.textContent).toContain('aaaa0001')
    expect(host.textContent).toContain('bbbb0002')
    expect(host.textContent).toContain('累计 2 次调用 · Token 2,940 / 1,410')
  } finally {
    await act(async () => root.unmount()); host.remove(); vi.unstubAllGlobals()
  }
})
