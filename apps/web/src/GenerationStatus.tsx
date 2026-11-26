import { useEffect, useState } from 'react'
import { formatElapsed, formatLatency, stepDisplayName, type TelemetrySummary } from './stability.js'

export default function GenerationStatus({ label, startedAt, previous }: {
  label: string
  startedAt: number
  previous?: TelemetrySummary | null
}) {
  const [now, setNow] = useState(() => Date.now())
  const [paused, setPaused] = useState(false)

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])

  const elapsed = formatElapsed(Math.max(0, Math.floor((now - startedAt) / 1000)))
  return (
    <section className="generation-status" aria-label="生成状态" data-paused={paused ? 'true' : undefined}>
      <div className="generation-status-head">
        <strong role="status">正在生成{label}</strong>
        <span className="generation-elapsed">已等待 {elapsed}</span>
      </div>
      <div className="generation-track" role="progressbar" aria-label={`正在生成${label}`} aria-valuetext={`已等待 ${elapsed}`}>
        <span className="generation-track-bar" />
      </div>
      <div className="generation-status-foot">
        <p className="generation-hint">生成期间保留当前内容；完成后自动更新，请不要重复提交。</p>
        {previous?.lastLatencyMs !== null && previous?.lastStepId && (
          <p className="generation-previous">
            上一节点（{stepDisplayName(previous.lastStepId)}）实际耗时 {formatLatency(previous.lastLatencyMs)}
          </p>
        )}
        <button type="button" className="generation-motion-toggle" onClick={() => setPaused(value => !value)}>
          {paused ? '恢复动画' : '暂停动画'}
        </button>
      </div>
    </section>
  )
}
