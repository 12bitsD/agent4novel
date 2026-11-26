// 页面共享的 UI 语义类与列表编辑 helper；颜色与动效参数统一由 styles.css 的 token 持有。
export const fieldClass = 'field'
export const btnPrimaryClass = 'btn btn-primary'
export const btnSecondaryClass = 'btn btn-secondary'
export const btnCompactClass = 'btn btn-compact'
export const cardClass = 'card'
export const chipClass = 'chip'
export const tabClass = 'tab'

export function replaceAt<T>(items: T[], index: number, next: T): T[] {
  return items.map((it, j) => (j === index ? next : it))
}

export function removeAt<T>(items: T[], index: number): T[] {
  return items.filter((_, j) => j !== index)
}

// Validation keeps its destination/focus while respecting the author's movement preference.
export function focusMaterialField(target: HTMLElement | null | undefined): void {
  if (!target) return
  target.focus()
  const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  target.scrollIntoView?.({ block: 'center', behavior: reduced ? 'auto' : 'smooth' })
}
