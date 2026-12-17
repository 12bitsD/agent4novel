import type { JsonValue, RpcRequestOptions, RpcResponse, RpcRouteTree } from '@agent4novel/contracts/generated/api'

export type { RpcResponse }
export type RpcBody = JsonValue

type CallArgs = {
  param?: Record<string, string>
  query?: Record<string, string | number | undefined>
  json?: unknown
}

function buildUrl(baseUrl: string, segments: string[], args: CallArgs): string {
  let path = segments.map(segment => segment.startsWith(':') ? args.param?.[segment.slice(1)] ?? '' : segment).join('/')
  path = `/${path}`
  if (args.query) {
    const search = new URLSearchParams()
    for (const [key, value] of Object.entries(args.query)) {
      if (value !== undefined) search.set(key, String(value))
    }
    const query = search.toString()
    if (query) path += `?${query}`
  }
  return `${baseUrl.replace(/\/$/, '')}${path}`
}

function createSegment(baseUrl: string, segments: string[]): unknown {
  return new Proxy(() => undefined, {
    get(_target, prop: string) {
      if (prop === '$get' || prop === '$post' || prop === '$put') {
        return (args?: CallArgs, options?: RpcRequestOptions): Promise<RpcResponse> => {
          const input = args ?? {}
          const method = prop.slice(1).toUpperCase()
          const init: RequestInit = { ...options?.init, method }
          if ('json' in input) {
            init.headers = { 'content-type': 'application/json', ...(options?.init?.headers ?? {}) }
            init.body = JSON.stringify(input.json)
          }
          return fetch(buildUrl(baseUrl, segments, input), init) as unknown as Promise<RpcResponse>
        }
      }
      return createSegment(baseUrl, [...segments, prop])
    },
  })
}

/** The single browser transport seam, typed from packages/contracts/openapi.json. */
export const rpcClient = createSegment('', []) as RpcRouteTree

export const encodedParam = (value: string): string => encodeURIComponent(value)

export function rpcOptions(signal?: AbortSignal): RpcRequestOptions | undefined {
  return signal === undefined ? undefined : { init: { signal } }
}

export async function readJson(response: RpcResponse): Promise<RpcBody> {
  return response.json()
}
