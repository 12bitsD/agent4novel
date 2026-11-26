import { useEffect, useId, useRef, useState } from 'react'

function prefersReducedMotion(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

// 所有关闭路径都默认取消；只有危险按钮执行确认动作。确认立即执行命令，取消在无动画时同步关闭。
export function ConfirmDialog({ title, description, cancelLabel, confirmLabel, onCancel, onConfirm }: {
  title: string; description: string; cancelLabel: string; confirmLabel: string; onCancel: () => void; onConfirm: () => void
}) {
  const titleId = useId()
  const descriptionId = useId()
  const backdrop = useRef<HTMLDivElement>(null)
  const dialog = useRef<HTMLDivElement>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  const closingRef = useRef(false)
  const [closing, setClosing] = useState(false)

  useEffect(() => {
    const previous = document.activeElement
    cancel.current?.focus()
    return () => { if (previous instanceof HTMLElement && previous.isConnected) previous.focus() }
  }, [])

  useEffect(() => {
    if (!closing) return
    const node = backdrop.current
    const animations = node?.getAnimations?.({ subtree: true }) ?? []
    if (animations.length === 0) {
      closingRef.current = false
      onCancel()
      return
    }
    let settled = false
    const finish = () => {
      if (settled) return
      settled = true
      closingRef.current = false
      onCancel()
    }
    const timer = setTimeout(finish, 300)
    void Promise.race([
      Promise.allSettled(animations.map(animation => animation.finished)),
      new Promise<void>(resolve => setTimeout(resolve, 300)),
    ]).then(() => { clearTimeout(timer); finish() })
    return () => clearTimeout(timer)
  }, [closing, onCancel])

  const requestCancel = () => {
    if (closingRef.current) return
    if (prefersReducedMotion() || !backdrop.current?.getAnimations) {
      onCancel()
      return
    }
    closingRef.current = true
    setClosing(true)
  }

  const closingAttr = closing ? 'true' : undefined
  return <div ref={backdrop} className="setting-modal-backdrop" data-closing={closingAttr} onClick={requestCancel}>
    <div className="setting-modal" ref={dialog} role="dialog" aria-modal="true" aria-labelledby={titleId} aria-describedby={descriptionId}
      data-closing={closingAttr}
      onClick={(event) => event.stopPropagation()} onKeyDown={(event) => {
        if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); requestCancel() }
        if (event.key === 'Tab') {
          const focusable = Array.from(dialog.current?.querySelectorAll<HTMLElement>('button:not(:disabled), [tabindex="0"]') ?? [])
          const first = focusable[0]
          const last = focusable.at(-1)
          if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
          if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
        }
      }}>
      <button type="button" aria-label="关闭弹窗，继续编辑" className="setting-modal-close" onClick={requestCancel}>×</button>
      <div className="setting-modal-mark" aria-hidden="true">!</div>
      <h2 id={titleId} className="section-heading">{title}</h2>
      <p id={descriptionId}>{description}</p>
      <div className="setting-actions">
        <button type="button" ref={cancel} className="btn btn-secondary" onClick={requestCancel}>{cancelLabel}</button>
        <button type="button" className="btn btn-primary" onClick={onConfirm}>{confirmLabel}</button>
      </div>
    </div>
  </div>
}
