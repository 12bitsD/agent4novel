import type { createApp } from './app.js'
import type { Hono } from 'hono'
import type { HonoBase } from 'hono/hono-base'
import type { BlankEnv } from 'hono/types'
import type { authorConfigRoutes } from './routes/author-config.js'
import type { badExampleRoutes } from './routes/bad-examples.js'
import type { settingExtensionRoutes } from './routes/setting-extensions.js'

type RouteSchema<T> = T extends HonoBase<infer _Env, infer Schema, infer _BasePath> ? Schema : never

/**
 * Production schema inferred from the runtime composition. Optional test
 * dependencies can omit handlers; their actual factories supply the fixed
 * production schema rather than a separately maintained route mirror.
 */
export type AppType = Hono<BlankEnv,
  RouteSchema<ReturnType<typeof createApp>>
  & RouteSchema<ReturnType<typeof authorConfigRoutes>>
  & RouteSchema<ReturnType<typeof badExampleRoutes>>
  & RouteSchema<ReturnType<typeof settingExtensionRoutes>>
>
