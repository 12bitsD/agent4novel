import { useEffect, useRef, useState } from 'react'
import type { DiagnosticResponse, LlmTelemetry } from '@agent4novel/contracts'
import { getWorkDiagnostics } from './api.js'
import { formatLatency, stepDisplayName, summarizeTelemetry } from './stability.js'

function tokenText(value: number | null): string {
  return value === null ? '未提供' : value.toLocaleString('zh-CN')
}

export default function ObservabilityPanel({ workId, inlineTelemetry }: {
  workId: string
  inlineTelemetry: readonly LlmTelemetry[]
}) {
  const [open, setOpen] = useState(false)
  const [data, setData] = useState<DiagnosticResponse | null>(null)
  const [failed, setFailed] = useState(false)
  const [copied, setCopied] = useState<string | null>(null)
  const requested = useRef(false)

  useEffect(() => {
    if (!open || requested.current) return
    requested.current = true
    let active = true
    getWorkDiagnostics(workId)
      .then(result => { if (active) setData(result) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [open, workId])

  const records = data ? data.telemetry : inlineTelemetry
  const summary = summarizeTelemetry(records)
  const lastCall = records.at(-1)
  const latest = [...records].reverse().slice(0, 8)

  const copyId = async (id: string) => {
    try {
      await navigator.clipboard?.writeText(id)
      setCopied(id)
    } catch {
      setCopied(null)
    }
  }

  return (
    <section className="observability-section" aria-label="运行观测">
      {lastCall ? (
        <p className="observability-latest">
          上一节点：{stepDisplayName(lastCall.stepId, lastCall.chapter)} · 耗时 {formatLatency(lastCall.latencyMs)}
          <span className="observability-tokens">（输入 {tokenText(lastCall.inputTokens ?? null)} / 输出 {tokenText(lastCall.outputTokens ?? null)} tokens）</span>
        </p>
      ) : (
        <p className="setting-muted">生成后可在此查看各节点耗时、Token 与错误分类。</p>
      )}
      <details className="observability-panel config-disclosure" open={open} onToggle={event => setOpen(event.currentTarget.open)}>
        <summary onClick={event => { event.preventDefault(); setOpen(value => !value) }}>运行观测{summary.totalCalls > 0 ? `（${summary.successCount} 成功 / ${summary.failureCount} 失败）` : ''}</summary>
        {summary.totalCalls > 0 && <p className="observability-retention">累计 {summary.totalCalls} 次调用 · Token {tokenText(summary.inputTokens)} / {tokenText(summary.outputTokens)}</p>}
        {failed && <p className="setting-notice" role="status">暂时无法读取诊断记录；下方仅显示本页最近操作的数据。</p>}
        {latest.length > 0 ? (
          <ul className="observability-list">
            {latest.map(item => (
              <li key={item.attemptId} className="observability-item" data-ok={item.ok ? 'true' : 'false'}>
                <div className="observability-row">
                  <strong>{stepDisplayName(item.stepId, item.chapter)}</strong>
                  <span>{item.ok ? '成功' : `失败（${item.error ?? 'unknown'}）`}</span>
                  <span>{formatLatency(item.latencyMs)}</span>
                </div>
                <div className="observability-meta">
                  <span>{item.model}</span>
                  <span>Token {tokenText(item.inputTokens ?? null)} / {tokenText(item.outputTokens ?? null)}</span>
                </div>
                <div className="observability-ids">
                  <code title={item.attemptId}>attempt …{item.attemptId.slice(-8)}</code>
                  {item.requestId && <code title={item.requestId}>req {item.requestId.slice(0, 8)}</code>}
                  <button type="button" onClick={() => void copyId(item.requestId ?? item.attemptId)}>
                    {copied === (item.requestId ?? item.attemptId) ? '已复制' : '复制追踪 ID'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        ) : open && !failed ? (
          <p className="setting-muted">当前进程内暂无模型调用记录。</p>
        ) : null}
        <p className="observability-retention">仅保留当前服务进程内记录（最多 1000 条），重启后清空。</p>
      </details>
    </section>
  )
}
