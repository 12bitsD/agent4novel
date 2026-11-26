import type { LlmTelemetry } from '@agent4novel/contracts'

export type TelemetrySummary = {
  totalCalls: number
  successCount: number
  failureCount: number
  lastLatencyMs: number | null
  lastStepId: string | null
  inputTokens: number | null
  outputTokens: number | null
}

export type FailureExplanation = {
  headline: string
  detail: string
  action: string
  code: string
}

export function summarizeTelemetry(records: readonly LlmTelemetry[]): TelemetrySummary {
  let successCount = 0
  let inputTokens: number | null = null
  let outputTokens: number | null = null
  for (const item of records) {
    if (item.ok) successCount += 1
    if (item.inputTokens !== undefined) inputTokens = (inputTokens ?? 0) + item.inputTokens
    if (item.outputTokens !== undefined) outputTokens = (outputTokens ?? 0) + item.outputTokens
  }
  const last = records.at(-1)
  return {
    totalCalls: records.length,
    successCount,
    failureCount: records.length - successCount,
    lastLatencyMs: last?.latencyMs ?? null,
    lastStepId: last?.stepId ?? null,
    inputTokens,
    outputTokens,
  }
}

export function formatLatency(ms: number): string {
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`
  const totalSeconds = Math.round(ms / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = String(totalSeconds % 60).padStart(2, '0')
  return `${minutes}m ${seconds}s`
}

export function formatElapsed(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds))
  if (safe < 60) return `${safe} 秒`
  const minutes = Math.floor(safe / 60)
  const rest = String(safe % 60).padStart(2, '0')
  return `${minutes} 分 ${rest} 秒`
}

export function stepDisplayName(stepId: string, chapter?: number): string {
  switch (stepId) {
    case 'caption': return '提炼稿'
    case 'creative': return '创意稿'
    case 'outline': return '大纲'
    case 'setting': return '设定'
    case 'beat': return chapter === undefined ? '章纲' : `第 ${chapter} 章章纲`
    case 'prose': return chapter === undefined ? '正文' : `第 ${chapter} 章正文`
    default: return stepId
  }
}

export function explainFailure(context: {
  code: string
  retryable?: boolean
  telemetryError?: string
  finishReason?: string
  inputBudget?: { actualLength: number; limit: number }
}): FailureExplanation {
  const retryAction = context.retryable ? '可直接重试当前步骤。' : '请核对作品内容与模型配置后重试。'
  const truncated = context.finishReason === 'length' || context.telemetryError === 'output-truncated'
  if (context.code === 'input-budget-exceeded') {
    const budget = context.inputBudget
    const size = budget ? `完整输入 ${budget.actualLength.toLocaleString('zh-CN')} / ${budget.limit.toLocaleString('zh-CN')} 字符，` : ''
    return {
      headline: '输入内容超出单次生成上限',
      detail: `${size}未调用模型，已有内容未改变。`,
      action: '请缩减前文或设定篇幅，或拆分补充想法后再提交。',
      code: context.code,
    }
  }
  if (truncated) {
    return {
      headline: '模型输出被长度上限截断',
      detail: '生成文本达到输出 token 上限，未通过结构校验；当前材料保持不变。',
      action: context.retryable ? '可重试当前步骤；若反复出现，请精简补充想法或检查该步骤配置。' : retryAction,
      code: context.code,
    }
  }
  switch (context.code) {
    case 'llm-timeout':
      return { headline: '模型响应超时', detail: '服务商在时限内未返回完整结果，已有内容和通过状态保持不变。', action: retryAction, code: context.code }
    case 'llm-unavailable':
      return { headline: '模型服务暂时不可用', detail: '无法连接到模型服务商，或对方暂时限流/过载；本次未生成新内容。', action: retryAction, code: context.code }
    case 'llm-invalid-output':
      return { headline: '模型输出结构不符合要求', detail: '模型返回的内容未通过节点结构校验，未写入正式产物。', action: retryAction, code: context.code }
    case 'advance-in-progress':
      return { headline: '已有生成任务正在进行', detail: '服务端正在处理同一作品的另一次推进，本次请求未重复执行。', action: '请稍后点击「刷新作品」查看最新状态，不要重复提交。', code: context.code }
    case 'version-conflict':
    case 'upstream-changed':
      return { headline: '作品内容已在别处更新', detail: '当前页面基线与服务端最新版本不一致，为避免覆盖修改已拒绝本次提交。', action: '请先核对服务器内容，再决定是否载入或重新编辑。', code: context.code }
    default:
      return { headline: '生成失败', detail: '本次步骤未能完成，已保存的内容与通过状态保持不变。', action: retryAction, code: context.code }
  }
}
