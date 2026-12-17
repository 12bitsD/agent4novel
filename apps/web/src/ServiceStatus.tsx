import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { AppConfig } from '@agent4novel/contracts'
import { getConfig, getHealth } from './api.js'

export type ServiceState = 'checking' | 'live' | 'demo' | 'offline'

export type ServiceStatusValue = {
  state: ServiceState
  config: AppConfig | null
  recheck: () => Promise<void>
  reportFailure: () => void
  reportHealthy: () => void
}

const ServiceStatusContext = createContext<ServiceStatusValue | null>(null)

export function useOptionalServiceStatus(): ServiceStatusValue | null {
  return useContext(ServiceStatusContext)
}

export function useServiceStatus(): ServiceStatusValue {
  const value = useContext(ServiceStatusContext)
  if (!value) throw new Error('useServiceStatus must be used within ServiceStatusProvider')
  return value
}

export function ServiceStatusProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<ServiceState>('checking')
  const [config, setConfig] = useState<AppConfig | null>(null)
  const configRef = useRef<AppConfig | null>(null)
  const sequence = useRef(0)

  const recheck = useCallback(async () => {
    const current = ++sequence.current
    setState(previous => previous === 'offline' ? 'checking' : previous)
    try {
      await getHealth()
      const nextConfig = await getConfig()
      if (current !== sequence.current) return
      configRef.current = nextConfig
      setConfig(nextConfig)
      setState(nextConfig.demo ? 'demo' : 'live')
    } catch {
      if (current === sequence.current) setState('offline')
    }
  }, [])

  useEffect(() => {
    void recheck()
    return () => { sequence.current += 1 }
  }, [recheck])

  const reportFailure = useCallback(() => setState('offline'), [])
  const reportHealthy = useCallback(() => {
    const known = configRef.current
    if (known) setState(previous => previous === 'checking' ? previous : known.demo ? 'demo' : 'live')
  }, [])

  const value = useMemo<ServiceStatusValue>(() => ({ state, config, recheck, reportFailure, reportHealthy }),
    [state, config, recheck, reportFailure, reportHealthy])
  return <ServiceStatusContext.Provider value={value}>{children}</ServiceStatusContext.Provider>
}

const labels: Record<ServiceState, string> = {
  checking: '正在检测本地服务…',
  live: '本地服务正常',
  demo: '本地服务正常 · 演示模式',
  offline: '本地服务连接异常',
}

export function ServiceStatusPill() {
  const service = useServiceStatus()
  if (!service) return null
  const [busy, setBusy] = useState(false)
  const reconnect = async () => {
    setBusy(true)
    try { await service.recheck() } finally { setBusy(false) }
  }
  return (
    <div className="service-status" role="status" data-service-state={service.state}>
      <span className="service-dot" aria-hidden="true" />
      <span>{labels[service.state]}</span>
      {service.state === 'offline' && (
        <button type="button" className="service-reconnect" disabled={busy} onClick={() => void reconnect()}>
          {busy ? '连接中…' : '重新连接'}
        </button>
      )}
    </div>
  )
}
