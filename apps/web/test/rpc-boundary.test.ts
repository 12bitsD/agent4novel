import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const sourceRoot = join(import.meta.dirname, '..', 'src')
const readSource = (file: string) => readFileSync(join(sourceRoot, file), 'utf8')

describe('typed RPC transport boundary', () => {
  it('keeps server access type-only and centralizes Hono transport', () => {
    const client = readSource('rpc-client.ts')
    expect(client).toContain("import type { AppType } from '@agent4novel/server/api'")
    expect(client).toContain("from 'hono/client'")

    for (const wrapper of ['api.ts', 'beat-api.ts', 'setting-api.ts', 'prose-api.ts']) {
      const source = readSource(wrapper)
      expect(source).not.toContain("from '@agent4novel/server")
      expect(source).not.toMatch(/\bfetch\s*\(/)
      expect(source).toContain("from './rpc-client.js'")
    }
  })

  it('pins the same Hono version in both sides of the type boundary', () => {
    const serverPackage = readFileSync(join(sourceRoot, '..', '..', 'server', 'package.json'), 'utf8')
    const webPackage = readFileSync(join(sourceRoot, '..', 'package.json'), 'utf8')
    expect(serverPackage).toMatch(/"hono": "4\.13\.3"/)
    expect(webPackage).toMatch(/"hono": "4\.13\.3"/)
  })
})
