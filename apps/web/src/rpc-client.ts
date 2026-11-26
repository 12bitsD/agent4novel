import { hc } from 'hono/client'
import type { AppType } from '@agent4novel/server/api'

/** The single browser transport seam for the production API. */
export const rpcClient = hc<AppType>('')

export const encodedParam = (value: string): string => encodeURIComponent(value)

export function rpcOptions(signal?: AbortSignal) {
  return signal === undefined ? undefined : { init: { signal } }
}

export type RpcBody = object | string | number | boolean | null
export type RpcResponse = { ok: boolean; status: number; json: () => Promise<RpcBody> }

export async function readJson(response: RpcResponse): Promise<RpcBody> {
  return response.json()
}
