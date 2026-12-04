import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname } from 'node:path'

const specPath = fileURLToPath(new URL('../packages/contracts/openapi.json', import.meta.url))
const outPath = fileURLToPath(new URL('../packages/contracts/src/generated/api.ts', import.meta.url))
const spec = JSON.parse(readFileSync(specPath, 'utf8'))

function tsType(schema) {
  if (!schema || Object.keys(schema).length === 0) return 'JsonValue'
  if (schema.$ref) return `components["schemas"][${JSON.stringify(schema.$ref.split('/').pop())}]`
  if (schema.not && Object.keys(schema.not).length === 0) return 'never'
  if (schema.const !== undefined) return JSON.stringify(schema.const)
  if (schema.enum) return schema.enum.map(v => JSON.stringify(v)).join(' | ') || 'never'
  if (schema.anyOf) return [...new Set(schema.anyOf.map(tsType))].join(' | ')
  if (schema.allOf) {
    const parts = schema.allOf.filter(sub => sub && Object.keys(sub).length > 0).map(tsType)
    if (parts.length > 0) return parts.map(part => (part.includes(' | ') ? `(${part})` : part)).join(' & ')
  }
  if (schema.type === 'string') return 'string'
  if (schema.type === 'integer' || schema.type === 'number') return 'number'
  if (schema.type === 'boolean') return 'boolean'
  if (schema.type === 'null') return 'null'
  if (schema.type === 'array') return `Array<${tsType(schema.items)}>`
  if (schema.type === 'object' || schema.properties) {
    const props = schema.properties ?? {}
    const required = new Set(schema.required ?? [])
    const entries = Object.entries(props).map(([key, sub]) => `  ${JSON.stringify(key)}${required.has(key) ? '' : '?'}: ${tsType(sub)}`)
    if (schema.additionalProperties && typeof schema.additionalProperties === 'object') {
      entries.push(`  [key: string]: ${tsType(schema.additionalProperties)}`)
    }
    if (entries.length === 0) return schema.additionalProperties === false ? 'Record<string, never>' : 'Record<string, JsonValue>'
    return `{ ${entries.map(line => line.trim()).join('; ')} }`
  }
  return 'JsonValue'
}

function insertRoute(tree, segments, method, signature) {
  let node = tree
  for (const segment of segments) {
    node[segment] = node[segment] ?? {}
    node = node[segment]
  }
  node[`$${method.toLowerCase()}`] = signature
}

function renderTree(node, indent) {
  const pad = '  '.repeat(indent)
  return Object.entries(node).map(([key, value]) => {
    const label = key.startsWith('$') ? key : JSON.stringify(key)
    if (typeof value === 'string') return `${pad}${label}: ${value}`
    return `${pad}${label}: {\n${renderTree(value, indent + 1)}\n${pad}}`
  }).join('\n')
}

const schemas = Object.entries(spec.components.schemas)
  .map(([name, schema]) => `  ${JSON.stringify(name)}: ${name === 'jsonValueSchema' ? 'JsonValue' : tsType(schema)}`)
  .join('\n')

const routeTree = {}
for (const [path, methods] of Object.entries(spec.paths)) {
  const segments = path.split('/').filter(Boolean).map(part => part.startsWith('{') ? `:${part.slice(1, -1)}` : part)
  for (const [method, op] of Object.entries(methods)) {
    const params = op.parameters ?? []
    const pathParams = params.filter(p => p.in === 'path')
    const queryParams = params.filter(p => p.in === 'query')
    const args = []
    if (pathParams.length > 0) {
      args.push(`param: { ${pathParams.map(p => `${p.name}: ${p.name === 'chapter' || p.name === 'version' ? 'string' : 'string'}`).join('; ')} }`)
    }
    if (queryParams.length > 0) {
      args.push(`query: { ${queryParams.map(p => `${p.name}${p.required ? '' : '?'}: ${tsType(p.schema)}`).join('; ')} }`)
    }
    const bodySchema = op.requestBody?.content?.['application/json']?.schema
    if (bodySchema) {
      let bodyType = tsType(bodySchema)
      if (bodySchema.$ref?.endsWith('/badExampleRequestSchema')) {
        bodyType = `Omit<${bodyType}, "note"> & { note?: string }`
      }
      args.push(`json: ${bodyType.replace(/\n/g, '\n  ')}`)
    }
    const signature = args.length > 0
      ? `(args: { ${args.join('; ')} }, options?: RpcRequestOptions) => Promise<RpcResponse>`
      : `(args?: undefined, options?: RpcRequestOptions) => Promise<RpcResponse>`
    insertRoute(routeTree, segments, method, signature)
  }
}

const output = `/* Generated from packages/contracts/openapi.json by scripts/generate-ts-types.mjs. Do not edit by hand. */
export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }

export interface components {
  schemas: {
${schemas}
  }
}

export type RpcRequestOptions = { init?: RequestInit }
export type RpcResponse = { ok: boolean; status: number; json: () => Promise<JsonValue> }

export interface paths {
${Object.keys(spec.paths).map(p => `  ${JSON.stringify(p)}: Record<string, never>`).join('\n')}
}

export type RpcRouteTree = {
${renderTree(routeTree, 1)}
}
`

mkdirSync(dirname(outPath), { recursive: true })
writeFileSync(outPath, output)
console.log(`Generated ${Object.keys(spec.components.schemas).length} schemas and ${Object.keys(spec.paths).length} paths -> ${outPath}`)
