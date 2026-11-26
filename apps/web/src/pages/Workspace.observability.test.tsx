// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Workspace from './Workspace.js'

const creative = {
  id: 'creative-1', workId: 'work-test', kind: 'creative', version: 1,
  humanStatus: 'approved', createdAt: '2026-09-09',
  content: { directions: [{ directionId: 'chosen', title: '已选定的创意', hook: '钩子',
    tags: [], synopsis: '梗概', characters: [], setting: [], payoffs: [], outline: [] }] },
}

const baseWork = {
  id: 'work-test', title: '作品', seed: '原始脑洞', config: {}, createdAt: '2026-09-09',
  artifacts: [creative], workflowState: 'ready-to-generate', nextStepId: 'outline', allowedActions: ['generate'],
  currentChapter: 1, chapters: [],
}

const priorCall = {
  requestId: '11111111-1111-4111-8111-111111111111', stepId: 'creative', attemptId: 'att-creative-1',
  model: 'deepseek:deepseek-chat', ok: true, latencyMs: 12400, inputTokens: 3000, outputTokens: 1500,
  finishReason: 'stop', promptChars: 900, promptHash: 'secret-prompt-hash', systemHash: 'secret-system-hash',
  configRevision: 0, configFiles: [],
}

const diagnostics = {
  workId: 'work-test', telemetry: [priorCall], commands: [],
  window: {
    processInstanceId: '22222222-2222-4222-8222-222222222222', retention: 'process-memory',
    llm: { capacity: 1000, oldestSeq: 1, latestSeq: 1, truncated: false },
    commands: { capacity: 1000, oldestSeq: null, latestSeq: null, truncated: false },
  },
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('Workspace stability indicators', () => {
  it('shows generation target, client wait time, previous step metrics and a pause control while generating', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    vi.useFakeTimers()
    let resolveAdvance: (value: Response) => void = () => {}
    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith('/advance')) return new Promise<Response>(resolve => { resolveAdvance = resolve })
      if (url.startsWith('/api/works/work-test/telemetry')) return Response.json(diagnostics)
      return Response.json(baseWork)
    })
    vi.stubGlobal('fetch', fetchMock)
    const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
    try {
      await act(async () => { root.render(<Workspace workId="work-test" onBack={() => {}} />); await vi.advanceTimersByTimeAsync(0) })
      await act(async () => {
        Array.from(host.querySelectorAll('button')).find(b => b.textContent === '生成大纲')!.click()
        await vi.advanceTimersByTimeAsync(0)
      })
      const card = host.querySelector('.generation-status')!
      expect(card.textContent).toContain('正在生成大纲')
      expect(card.textContent).toContain('已等待 0 秒')
      await act(async () => { await vi.advanceTimersByTimeAsync(5000) })
      expect(host.querySelector('.generation-status')?.textContent).toContain('已等待 5 秒')
      const pause = Array.from(card.querySelectorAll('button')).find(b => b.textContent === '暂停动画')!
      await act(async () => pause.click())
      expect(host.querySelector('.generation-status')?.getAttribute('data-paused')).toBe('true')
      await act(async () => {
        resolveAdvance(Response.json({ kind: 'advanced', stepId: 'outline', state: { workId: 'work-test', stage: 'awaiting-approval', nextStepId: null }, telemetry: [priorCall] }))
        await vi.advanceTimersByTimeAsync(0)
      })
      expect(host.textContent).toContain('上一节点')
      expect(host.textContent).toContain('12.4s')
      expect(host.textContent).not.toContain('secret-prompt-hash')
    } finally {
      await act(async () => root.unmount()); host.remove()
    }
  })

  it('explains a retryable timeout with the original code and exposes diagnostics in the inspector', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    let failed = false
    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith('/advance')) {
        failed = true
        return Response.json({
          kind: 'failed', stepId: 'outline', code: 'llm-timeout', retryable: true, attemptId: 'att-outline-1',
          state: { workId: 'work-test', stage: 'ready', nextStepId: 'outline' },
          telemetry: [{ ...priorCall, stepId: 'outline', ok: false, latencyMs: 30000, error: 'timeout', inputTokens: undefined, outputTokens: undefined }],
        })
      }
      if (url.startsWith('/api/works/work-test/telemetry')) return Response.json(diagnostics)
      return Response.json({ ...baseWork, workflowState: failed ? 'failed' : 'ready-to-generate' })
    })
    vi.stubGlobal('fetch', fetchMock)
    const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
    try {
      await act(async () => root.render(<Workspace workId="work-test" onBack={() => {}} />))
      await act(async () => Array.from(host.querySelectorAll('button')).find(b => b.textContent === '生成大纲')!.click())
      const alert = host.querySelector('[role="alert"]')!
      expect(alert.textContent).toContain('模型响应超时')
      expect(alert.textContent).toContain('可直接重试当前步骤。')
      expect(alert.textContent).toContain('llm-timeout')

      const summary = Array.from(host.querySelectorAll('summary')).find(item => item.textContent?.includes('运行观测'))!
      await act(async () => summary.click())
      expect(fetchMock.mock.calls.some(([url]) => url.startsWith('/api/works/work-test/telemetry'))).toBe(true)
      const panel = host.querySelector('.observability-panel')!
      expect(panel.textContent).toContain('12.4s')
      expect(panel.textContent).toContain('3,000')
      expect(panel.textContent).toContain('1,500')
      expect(panel.textContent).toContain('重启后清空')
      expect(panel.textContent).not.toContain('secret-system-hash')
    } finally {
      await act(async () => root.unmount()); host.remove()
    }
  })
})
