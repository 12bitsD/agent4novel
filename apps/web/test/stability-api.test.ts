import { afterEach, describe, expect, it, vi } from 'vitest'
import { getHealth, getWorkDiagnostics } from '../src/api.js'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const diagnostic = {
  workId: 'work/1',
  telemetry: [{
    requestId: '11111111-1111-4111-8111-111111111111', stepId: 'prose', chapter: 1, attemptId: 'att-1',
    model: 'deepseek:deepseek-chat', ok: true, latencyMs: 1520, inputTokens: 2100, outputTokens: 900,
    finishReason: 'stop', promptChars: 500, promptHash: 'p', systemHash: 's', configRevision: 0, configFiles: [],
  }],
  commands: [],
  window: {
    processInstanceId: '22222222-2222-4222-8222-222222222222', retention: 'process-memory',
    llm: { capacity: 1000, oldestSeq: 1, latestSeq: 1, truncated: false },
    commands: { capacity: 1000, oldestSeq: null, latestSeq: null, truncated: false },
  },
}

describe('getHealth', () => {
  it('requests /api/health once and validates the ok envelope', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ status: 'ok' }))
    vi.stubGlobal('fetch', fetcher)
    await expect(getHealth()).resolves.toEqual({ status: 'ok' })
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0][0]).toBe('/api/health')
  })

  it.each([
    ['malformed 200', Response.json({ status: 'ready' }), 'invalid-response'],
    ['server error', Response.json({ code: 'internal-error', message: 'down', retryable: false }, { status: 500 }), 'internal-error'],
    ['unparseable 500', new Response('<html>bad gateway</html>', { status: 500 }), 'invalid-response'],
  ])('rejects %s without writeOutcome', async (_label, response, code) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))
    const error = await getHealth().catch(value => value)
    expect(error).toMatchObject({ code })
    expect(error.writeOutcome).toBeUndefined()
  })

  it('stops waiting after the 3 second health deadline and aborts the request', async () => {
    vi.useFakeTimers()
    let observedSignal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => new Promise<Response>(() => {
      observedSignal = init?.signal ?? undefined
    })))
    const pending = getHealth()
    const assertion = expect(pending).rejects.toThrow('请求超时')
    await vi.advanceTimersByTimeAsync(3000)
    await assertion
    expect(observedSignal?.aborted).toBe(true)
  })
})

describe('getWorkDiagnostics', () => {
  it('encodes the work id and optional filters and validates the response', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json(diagnostic))
    vi.stubGlobal('fetch', fetcher)
    const result = await getWorkDiagnostics('work/1', { requestId: '11111111-1111-4111-8111-111111111111' })
    expect(result.telemetry).toHaveLength(1)
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0][0]).toBe('/api/works/work%2F1/telemetry?requestId=11111111-1111-4111-8111-111111111111')
  })

  it('rejects a diagnostic payload belonging to another work', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ ...diagnostic, workId: 'other' })))
    await expect(getWorkDiagnostics('work/1')).rejects.toMatchObject({ code: 'invalid-response' })
  })

  it('rejects malformed telemetry entries instead of rendering untrusted fields', async () => {
    const malformed = { ...diagnostic, telemetry: [{ stepId: 'prose', ok: 'yes' }] }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(malformed)))
    await expect(getWorkDiagnostics('work/1')).rejects.toMatchObject({ code: 'invalid-response' })
  })
})
