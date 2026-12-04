import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { buildOpenApiDocument, buildOpenApiSpec } from '../src/openapi.js'
import { productionApiRouteInventory, toOpenApiPath } from '../src/route-inventory.js'

const specPath = fileURLToPath(new URL('../openapi.json', import.meta.url))

function collectRefs(value: unknown, refs: string[] = []): string[] {
  if (Array.isArray(value)) {
    for (const item of value) collectRefs(item, refs)
  } else if (value && typeof value === 'object') {
    for (const [key, child] of Object.entries(value)) {
      if (key === '$ref' && typeof child === 'string') refs.push(child)
      else collectRefs(child, refs)
    }
  }
  return refs
}

describe('OpenAPI 3.1 frozen HTTP contract', () => {
  it('covers every production route, method and documented status code', () => {
    const spec = buildOpenApiDocument()
    expect(spec.openapi).toBe('3.1.0')
    expect(productionApiRouteInventory).toHaveLength(33)
    for (const row of productionApiRouteInventory) {
      const path = toOpenApiPath(row.path)
      const operation = spec.paths[path]?.[row.method.toLowerCase() as 'get' | 'post' | 'put']
      expect(operation, `${row.method} ${path}`).toBeDefined()
      for (const status of [...row.success.statuses, ...row.error.statuses]) {
        expect(operation?.responses[String(status)], `${row.method} ${path} -> ${status}`).toBeDefined()
      }
      if (row.input.json.endsWith('Schema')) {
        expect(operation?.requestBody?.content['application/json']?.schema).toBeDefined()
      }
    }
  })

  it('resolves every local schema reference', () => {
    const spec = buildOpenApiDocument()
    const refs = collectRefs(spec)
    expect(refs.length).toBeGreaterThan(20)
    for (const ref of refs) {
      expect(ref.startsWith('#/components/schemas/')).toBe(true)
      const name = ref.slice('#/components/schemas/'.length)
      expect(spec.components.schemas[name], `missing schema ${name}`).toBeDefined()
    }
  })

  it('matches the committed openapi.json artifact without drift from Zod contracts', () => {
    const committed = JSON.parse(readFileSync(specPath, 'utf8'))
    expect(committed).toEqual(buildOpenApiDocument())
    expect(buildOpenApiSpec()).toEqual(committed)
  })

  it('preserves tightest chained bounds and trim semantics from Zod', () => {
    const spec = buildOpenApiSpec()
    const pack = spec.components.schemas.creativePackSchema
    const props = pack.properties as Record<string, Record<string, unknown>>
    expect((props.payoffs.items as Record<string, unknown>).maxLength).toBe(100)
    expect((props.outline as Record<string, unknown>).items).toEqual({ $ref: '#/components/schemas/outlineHintSchema' })
    expect(props.title['x-trim']).toBe('before')
    const ext = spec.components.schemas.settingExtensionDraftSchema
    const extProps = ext.properties as Record<string, Record<string, unknown>>
    expect(extProps.title['x-trim']).toBe('after')
  })
})
