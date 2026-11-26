import { describe, expect, it } from 'vitest'
import type { LlmTelemetry } from '@agent4novel/contracts'
import { explainFailure, formatElapsed, formatLatency, stepDisplayName, summarizeTelemetry } from './stability.js'

function record(patch: Partial<LlmTelemetry>): LlmTelemetry {
  return {
    stepId: 'outline', attemptId: 'attempt-1', model: 'deepseek:deepseek-chat', ok: true,
    latencyMs: 1200, promptChars: 100, promptHash: 'p', systemHash: 's', configRevision: 0, configFiles: [],
    ...patch,
  }
}

describe('summarizeTelemetry', () => {
  it('returns an honest empty summary without fabricating zeros for unknown tokens or latency', () => {
    expect(summarizeTelemetry([])).toEqual({
      totalCalls: 0, successCount: 0, failureCount: 0,
      lastLatencyMs: null, lastStepId: null, inputTokens: null, outputTokens: null,
    })
  })

  it('counts successes and failures and keeps the latest call latency and step', () => {
    const summary = summarizeTelemetry([
      record({ stepId: 'caption', ok: true, latencyMs: 800, inputTokens: 100, outputTokens: 50 }),
      record({ stepId: 'creative', ok: false, latencyMs: 3400, error: 'output-truncated', inputTokens: 200, outputTokens: 300 }),
    ])
    expect(summary).toEqual({
      totalCalls: 2, successCount: 1, failureCount: 1,
      lastLatencyMs: 3400, lastStepId: 'creative', inputTokens: 300, outputTokens: 350,
    })
  })

  it('keeps token totals null when no provider reported token usage', () => {
    const summary = summarizeTelemetry([record({ latencyMs: 500 }), record({ latencyMs: 700 })])
    expect(summary.inputTokens).toBeNull()
    expect(summary.outputTokens).toBeNull()
    expect(summary.lastLatencyMs).toBe(700)
  })

  it('sums only reported token fields when usage is partially available', () => {
    const summary = summarizeTelemetry([
      record({ inputTokens: 120 }),
      record({ outputTokens: 80 }),
    ])
    expect(summary.inputTokens).toBe(120)
    expect(summary.outputTokens).toBe(80)
  })
})

describe('formatLatency and formatElapsed', () => {
  it('formats sub-second and second latencies with tabular-friendly precision', () => {
    expect(formatLatency(420)).toBe('0.4s')
    expect(formatLatency(12400)).toBe('12.4s')
    expect(formatLatency(65000)).toBe('1m 05s')
  })

  it('formats client wait time as seconds and minutes without implying server progress', () => {
    expect(formatElapsed(0)).toBe('0 秒')
    expect(formatElapsed(9)).toBe('9 秒')
    expect(formatElapsed(65)).toBe('1 分 05 秒')
    expect(formatElapsed(125)).toBe('2 分 05 秒')
  })
})

describe('stepDisplayName', () => {
  it('uses domain terms and binds chapter numbers only to chapter kinds', () => {
    expect(stepDisplayName('caption')).toBe('提炼稿')
    expect(stepDisplayName('creative')).toBe('创意稿')
    expect(stepDisplayName('outline')).toBe('大纲')
    expect(stepDisplayName('setting')).toBe('设定')
    expect(stepDisplayName('beat', 2)).toBe('第 2 章章纲')
    expect(stepDisplayName('prose', 3)).toBe('第 3 章正文')
  })
})

describe('explainFailure', () => {
  it('explains model timeouts with retry guidance when retryable', () => {
    expect(explainFailure({ code: 'llm-timeout', retryable: true })).toEqual({
      headline: '模型响应超时',
      detail: '服务商在时限内未返回完整结果，已有内容和通过状态保持不变。',
      action: '可直接重试当前步骤。',
      code: 'llm-timeout',
    })
  })

  it('explains output truncation from finishReason length or telemetry classification', () => {
    const result = explainFailure({ code: 'llm-invalid-output', retryable: true, telemetryError: 'output-truncated', finishReason: 'length' })
    expect(result.headline).toBe('模型输出被长度上限截断')
    expect(result.detail).toContain('未通过结构校验')
    expect(result.action).toContain('重试')
  })

  it('explains schema mismatch separately from truncation', () => {
    const result = explainFailure({ code: 'llm-invalid-output', telemetryError: 'output-schema' })
    expect(result.headline).toBe('模型输出结构不符合要求')
    expect(result.code).toBe('llm-invalid-output')
  })

  it('reports exact input budget numbers without calling the model', () => {
    const result = explainFailure({ code: 'input-budget-exceeded', inputBudget: { actualLength: 401000, limit: 400000 } })
    expect(result.headline).toBe('输入内容超出单次生成上限')
    expect(result.detail).toContain('401,000')
    expect(result.detail).toContain('400,000')
    expect(result.detail).toContain('未调用模型')
    expect(result.action).toContain('缩减')
  })

  it('explains concurrent generation lock conflicts without suggesting duplicate writes', () => {
    const result = explainFailure({ code: 'advance-in-progress' })
    expect(result.headline).toBe('已有生成任务正在进行')
    expect(result.action).toContain('刷新作品')
  })

  it('keeps the original code visible for unclassified failures', () => {
    const result = explainFailure({ code: 'custom-provider-error' })
    expect(result.code).toBe('custom-provider-error')
    expect(result.headline).toBe('生成失败')
  })
})
