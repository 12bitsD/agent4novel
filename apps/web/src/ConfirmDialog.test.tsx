// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ConfirmDialog } from './ConfirmDialog.js'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  delete (HTMLElement.prototype as unknown as Record<string, unknown>).getAnimations
})

function renderDialog(onCancel = vi.fn(), onConfirm = vi.fn()) {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div'); document.body.append(host); const root = createRoot(host)
  return { host, root, onCancel, onConfirm }
}

const props = { title: '离开？', description: '未保存修改', cancelLabel: '继续编辑', confirmLabel: '离开' }

describe('ConfirmDialog motion coordination', () => {
  it('cancels synchronously when no exit animation is running', async () => {
    const { host, root, onCancel } = renderDialog()
    try {
      await act(async () => root.render(<ConfirmDialog {...props} onCancel={onCancel} onConfirm={() => {}} />))
      await act(async () => document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })))
      expect(onCancel).toHaveBeenCalledTimes(1)
    } finally {
      await act(async () => root.unmount()); host.remove()
    }
  })

  it('marks the dialog closing and settles active exit animations before calling onCancel once', async () => {
    let finish: () => void = () => {}
    const animation = { finished: new Promise<void>(resolve => { finish = resolve }) }
    const getAnimations = vi.fn(() => [animation])
    Object.defineProperty(HTMLElement.prototype, 'getAnimations', { configurable: true, value: getAnimations })
    const { host, root, onCancel } = renderDialog()
    try {
      await act(async () => root.render(<ConfirmDialog {...props} onCancel={onCancel} onConfirm={() => {}} />))
      const panel = host.querySelector<HTMLElement>('[role="dialog"]')!
      await act(async () => panel.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })))
      expect(host.querySelector('[role="dialog"]')?.getAttribute('data-closing')).toBe('true')
      expect(onCancel).not.toHaveBeenCalled()
      await act(async () => panel.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })))
      expect(onCancel).not.toHaveBeenCalled()
      await act(async () => finish())
      expect(onCancel).toHaveBeenCalledTimes(1)
    } finally {
      await act(async () => { root.unmount(); host.remove() })
    }
  })

  it('runs onConfirm immediately without waiting for exit animations', async () => {
    Object.defineProperty(HTMLElement.prototype, 'getAnimations', {
      configurable: true, value: () => [{ finished: new Promise<void>(() => {}) }],
    })
    const onCancel = vi.fn(), onConfirm = vi.fn()
    const { host, root } = renderDialog(onCancel, onConfirm)
    try {
      await act(async () => root.render(<ConfirmDialog {...props} onCancel={onCancel} onConfirm={onConfirm} />))
      const confirm = Array.from(host.querySelectorAll('button')).find(button => button.textContent === '离开')!
      await act(async () => confirm.click())
      expect(onConfirm).toHaveBeenCalledTimes(1)
      expect(onCancel).not.toHaveBeenCalled()
    } finally {
      await act(async () => { root.unmount(); host.remove() })
    }
  })

  it('closes synchronously on cancel when reduced motion is requested', async () => {
    const getAnimations = vi.fn(() => [{ finished: new Promise<void>(() => {}) }])
    Object.defineProperty(HTMLElement.prototype, 'getAnimations', { configurable: true, value: getAnimations })
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })))
    const { host, root, onCancel } = renderDialog()
    try {
      await act(async () => root.render(<ConfirmDialog {...props} onCancel={onCancel} onConfirm={() => {}} />))
      const cancel = Array.from(host.querySelectorAll('button')).find(button => button.textContent === '继续编辑')!
      await act(async () => cancel.click())
      expect(onCancel).toHaveBeenCalledTimes(1)
      expect(getAnimations).not.toHaveBeenCalled()
    } finally {
      await act(async () => { root.unmount(); host.remove() })
    }
  })
})
