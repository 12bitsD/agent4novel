import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { productionApiRouteInventory } from '@agent4novel/contracts'

const sourceRoot = join(import.meta.dirname, '..', 'src')
const readSource = (file: string) => readFileSync(join(sourceRoot, file), 'utf8')

describe('OpenAPI-typed RPC transport boundary', () => {
  it('decouples Web from the server package and Hono, using generated OpenAPI types', () => {
    const client = readSource('rpc-client.ts')
    expect(client).not.toContain('@agent4novel/server')
    expect(client).not.toContain('hono/client')
    expect(client).toContain('generated/api')

    for (const wrapper of ['api.ts', 'beat-api.ts', 'setting-api.ts', 'prose-api.ts']) {
      const source = readSource(wrapper)
      expect(source).not.toContain("from '@agent4novel/server")
      expect(source).not.toMatch(/\bfetch\s*\(/)
      expect(source).toContain("from './rpc-client.js'")
    }
  })

  it('removes server and Hono runtime dependencies from the Web manifest', () => {
    const webPackage = JSON.parse(readFileSync(join(sourceRoot, '..', 'package.json'), 'utf8'))
    expect(webPackage.dependencies?.hono).toBeUndefined()
    expect(webPackage.devDependencies?.['@agent4novel/server']).toBeUndefined()
  })

  it('covers every production route in the generated OpenAPI path map', () => {
    const generated = readFileSync(fileURLToPath(new URL('../../../packages/contracts/src/generated/api.ts', import.meta.url)), 'utf8')
    for (const row of productionApiRouteInventory) {
      const openApiPath = row.path.replace(/:([A-Za-z0-9_]+)/g, '{$1}')
      expect(generated).toContain(`"${openApiPath}"`)
    }
  })
})
