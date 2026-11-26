import type { MiddlewareHandler } from 'hono'
import type { BlankEnv } from 'hono/types'
import type { z } from 'zod'

type JsonInput<T extends object> = {
  in: { json: T }
  out: { json: T }
}

/**
 * Adds Hono's typed input metadata without taking ownership of request
 * parsing.  The production handlers keep their existing parsers and error
 * mapping; this middleware validates a clone and leaves the original stream
 * available to those handlers.
 */
export function typedJson<T extends object, Path extends string = string>(schema: z.ZodType<T>): MiddlewareHandler<BlankEnv, Path, JsonInput<T>> {
  return async (c, next) => {
    try {
      const parsed = schema.safeParse(await c.req.raw.clone().json())
      if (parsed.success) c.req.addValidatedData('json', parsed.data)
    } catch {
      // The handler owns malformed-body semantics and must receive the
      // original request so its existing error envelope is preserved.
    }
    return next()
  }
}

export function typedQuery<T extends object, Path extends string = string>(schema: z.ZodType<T>): MiddlewareHandler<BlankEnv, Path, { in: { query: T }; out: { query: T } }> {
  return async (c, next) => {
    const parsed = schema.safeParse(c.req.queries())
    if (parsed.success) c.req.addValidatedData('query', parsed.data)
    return next()
  }
}
