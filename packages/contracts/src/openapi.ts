import document from '../openapi.json'
import { z } from 'zod'
import * as contracts from './index.js'
import { productionApiRouteInventory, toOpenApiPath } from './route-inventory.js'

export type JsonSchema = Record<string, unknown>

export type OpenApiOperation = {
  operationId: string
  tags: string[]
  parameters?: Array<Record<string, unknown>>
  requestBody?: { required: boolean; content: Record<string, { schema: JsonSchema }> }
  responses: Record<string, { description: string; content?: Record<string, { schema: JsonSchema }> }>
}

export type OpenApiDocument = {
  openapi: string
  info: { title: string; version: string }
  paths: Record<string, Partial<Record<'get' | 'post' | 'put', OpenApiOperation>>>
  components: { schemas: Record<string, JsonSchema> }
}

const SAFE_INT = Number.MAX_SAFE_INTEGER

type Check = { kind: string; value?: number; inclusive?: boolean; regex?: RegExp; offset?: boolean }

function unwrapOptional(schema: z.ZodTypeAny): { schema: z.ZodTypeAny; optional: boolean; defaultValue?: unknown } {
  if (schema instanceof z.ZodOptional) return { ...unwrapOptional(schema._def.innerType as z.ZodTypeAny), optional: true }
  if (schema instanceof z.ZodDefault) {
    const inner = unwrapOptional(schema._def.innerType as z.ZodTypeAny)
    return { ...inner, optional: true, defaultValue: schema._def.defaultValue() }
  }
  if (schema instanceof z.ZodUndefined) return { schema, optional: true }
  return { schema, optional: false }
}

function probeRefinement(inner: z.ZodTypeAny, fn: unknown): JsonSchema {
  if (typeof fn !== 'function') return {}
  let base = inner
  while (base instanceof z.ZodEffects || base instanceof z.ZodOptional || base instanceof z.ZodNullable || base instanceof z.ZodDefault) {
    base = base instanceof z.ZodEffects ? (base._def.schema as z.ZodTypeAny) : (base._def.innerType as z.ZodTypeAny)
  }
  const call = (v: unknown): boolean | undefined => {
    try {
      const result = (fn as (value: unknown, ctx: { addIssue: () => void }) => unknown)(v, { addIssue() {} })
      return typeof result === 'boolean' ? result : undefined
    } catch {
      return undefined
    }
  }
  if (base instanceof z.ZodString && call('   ') === false && call('ok') === true) {
    return { 'x-non-blank': true }
  }
  if (base instanceof z.ZodArray && call(['a', 'a']) === false && call(['a', 'b']) === true) {
    return { uniqueItems: true }
  }
  return {}
}

function trimTransform(fn: unknown): boolean {
  return typeof fn === 'function' && /=>\s*\w+\.trim\(\)/.test(fn.toString())
}

export function buildOpenApiSpec(): OpenApiDocument {
  const exported = Object.entries(contracts)
    .filter((entry): entry is [string, z.ZodTypeAny] => entry[0].endsWith('Schema') && entry[1] instanceof z.ZodType)
    .sort(([a], [b]) => a.localeCompare(b))
  const namesByInstance = new Map<z.ZodTypeAny, string>()
  for (const [name, schema] of exported) {
    if (!namesByInstance.has(schema)) namesByInstance.set(schema, name)
  }

  const convert = (node: z.ZodTypeAny, root: z.ZodTypeAny): JsonSchema => {
    if (node !== root && namesByInstance.has(node)) {
      return { $ref: `#/components/schemas/${namesByInstance.get(node)}` }
    }
    if (node instanceof z.ZodEffects) {
      const effect = node._def.effect
      const inner = convert(node._def.schema as z.ZodTypeAny, root)
      if (effect.type === 'transform' && trimTransform(effect.transform)) return { ...inner, 'x-trim': 'after' }
      if (effect.type === 'refinement') return { ...inner, ...probeRefinement(node._def.schema as z.ZodTypeAny, effect.refinement) }
      return inner
    }
    if (node instanceof z.ZodPipeline) return convert(node._def.out as z.ZodTypeAny, root)
    if (node instanceof z.ZodOptional || node instanceof z.ZodNullable) {
      const inner = convert(node._def.innerType as z.ZodTypeAny, root)
      return node instanceof z.ZodNullable ? { anyOf: [inner, { type: 'null' }] } : inner
    }
    if (node instanceof z.ZodDefault) {
      return { ...convert(node._def.innerType as z.ZodTypeAny, root), default: node._def.defaultValue() }
    }
    if (node instanceof z.ZodLazy) {
      const target = node._def.getter() as z.ZodTypeAny
      if (node === root) {
        const out = convert(target, target)
        return out
      }
      return {}
    }
    if (node instanceof z.ZodString) {
      const out: JsonSchema = { type: 'string' }
      let min: number | undefined
      let max: number | undefined
      let trimmed = false
      const checks = node._def.checks as Check[]
      for (const check of checks) {
        if (check.kind === 'trim') {
          if (min === undefined && max === undefined) trimmed = true
        } else if (check.kind === 'min') {
          min = Math.max(min ?? 0, check.value ?? 0)
        } else if (check.kind === 'max') {
          max = Math.min(max ?? Number.MAX_SAFE_INTEGER, check.value ?? Number.MAX_SAFE_INTEGER)
        } else if (check.kind === 'length') {
          min = check.value
          max = check.value
        } else if (check.kind === 'regex' && check.regex) {
          out.pattern = check.regex.source
        } else if (check.kind === 'uuid') {
          out.format = 'uuid'
        } else if (check.kind === 'datetime') {
          out.format = 'date-time'
          if (check.offset) out['x-datetime-offset'] = true
        }
      }
      if (min !== undefined) out.minLength = min
      if (max !== undefined) out.maxLength = max
      if (trimmed) out['x-trim'] = 'before'
      return out
    }
    if (node instanceof z.ZodNumber) {
      const checks = node._def.checks as Check[]
      const isInt = checks.some(c => c.kind === 'int')
      const out: JsonSchema = { type: isInt ? 'integer' : 'number' }
      for (const check of checks) {
        if (check.kind === 'min') {
          if (check.inclusive === false) out.exclusiveMinimum = check.value
          else out.minimum = Math.max(typeof out.minimum === 'number' ? out.minimum : -Infinity, check.value ?? 0)
        } else if (check.kind === 'max') {
          if (check.inclusive === false) out.exclusiveMaximum = check.value
          else out.maximum = Math.min(typeof out.maximum === 'number' ? out.maximum : Infinity, check.value ?? 0)
        }
      }
      return out
    }
    if (node instanceof z.ZodBoolean) return { type: 'boolean' }
    if (node instanceof z.ZodNull) return { type: 'null' }
    if (node instanceof z.ZodNever || node instanceof z.ZodUndefined) return { not: {} }
    if (node instanceof z.ZodLiteral) {
      const value = node._def.value as string | number | boolean
      return { type: typeof value, const: value }
    }
    if (node instanceof z.ZodEnum) return { type: 'string', enum: [...(node._def.values as string[])] }
    if (node instanceof z.ZodArray) {
      const out: JsonSchema = { type: 'array', items: convert(node._def.type as z.ZodTypeAny, root) }
      if (node._def.minLength) out.minItems = node._def.minLength.value
      if (node._def.maxLength) out.maxItems = node._def.maxLength.value
      if (node._def.exactLength) {
        out.minItems = node._def.exactLength.value
        out.maxItems = node._def.exactLength.value
      }
      return out
    }
    if (node instanceof z.ZodObject) {
      const shape = node._def.shape() as Record<string, z.ZodTypeAny>
      const properties: Record<string, JsonSchema> = {}
      const required: string[] = []
      for (const [key, value] of Object.entries(shape)) {
        const unwrapped = unwrapOptional(value)
        properties[key] = convert(value, root)
        void unwrapped
        const optional = value instanceof z.ZodOptional || value instanceof z.ZodDefault || value instanceof z.ZodUndefined
          || (value instanceof z.ZodEffects && (value._def.schema instanceof z.ZodOptional || value._def.schema instanceof z.ZodUndefined))
        if (!optional) required.push(key)
      }
      const unknownKeys = node._def.unknownKeys as string
      const out: JsonSchema = { type: 'object', properties }
      if (required.length > 0) out.required = required
      if (unknownKeys === 'strict') out.additionalProperties = false
      return out
    }
    if (node instanceof z.ZodRecord) return { type: 'object', additionalProperties: convert(node._def.valueType as z.ZodTypeAny, root) }
    if (node instanceof z.ZodUnion) return { anyOf: (node._def.options as z.ZodTypeAny[]).map(o => convert(o, root)) }
    if (node instanceof z.ZodDiscriminatedUnion) {
      const options = [...(node._def.options as Map<string, z.ZodTypeAny>).values()]
      return { anyOf: options.map(o => convert(o, root)) }
    }
    throw new Error(`Unsupported Zod schema node: ${node._def.typeName}`)
  }

  const schemas: Record<string, JsonSchema> = {}
  for (const [name, schema] of exported) {
    if (schema === contracts.jsonValueSchema) {
      schemas[name] = {
        anyOf: [
          { type: 'string' },
          { type: 'number' },
          { type: 'boolean' },
          { type: 'null' },
          { type: 'array', items: { $ref: '#/components/schemas/jsonValueSchema' } },
          { type: 'object', additionalProperties: { $ref: '#/components/schemas/jsonValueSchema' } },
        ],
      }
      continue
    }
    schemas[name] = convert(schema, schema)
  }

  const schemaRef = (name: string): JsonSchema => {
    if (!schemas[name]) throw new Error(`route inventory references unknown schema: ${name}`)
    return { $ref: `#/components/schemas/${name}` }
  }

  const stringParam = (name: string, location: 'path' | 'query', required: boolean) => ({
    name,
    in: location,
    required,
    schema: location === 'path' && (name === 'chapter' || name === 'version')
      ? { type: 'integer', minimum: 1 }
      : { type: 'string' },
  })

  const paths: OpenApiDocument['paths'] = {}
  for (const row of productionApiRouteInventory) {
    const path = toOpenApiPath(row.path)
    const params: Array<Record<string, unknown>> = []
    for (const match of row.path.matchAll(/:([A-Za-z0-9_]+)/g)) {
      params.push(stringParam(match[1], 'path', true))
    }
    if (row.input.query === 'artifactId: string') {
      params.push(stringParam('artifactId', 'query', true))
    } else if (row.input.query === 'chapter?: string, after?: string') {
      params.push(stringParam('chapter', 'query', false), stringParam('after', 'query', false))
    } else if (row.input.query.endsWith('Schema')) {
      const querySchema = schemas[row.input.query]
      const required = new Set((querySchema.required as string[] | undefined) ?? [])
      for (const [key, prop] of Object.entries((querySchema.properties as Record<string, JsonSchema> | undefined) ?? {})) {
        params.push({ name: key, in: 'query', required: required.has(key), schema: prop })
      }
    }
    const responses: OpenApiOperation['responses'] = {}
    for (const status of row.success.statuses) {
      responses[String(status)] = { description: 'Success', content: { 'application/json': { schema: schemaRef(row.success.schema) } } }
    }
    for (const status of row.error.statuses) {
      responses[String(status)] = { description: 'Error', content: { 'application/json': { schema: schemaRef(row.error.schema) } } }
    }
    const slug = toOpenApiPath(row.path).replace(/^\/api\//, '').replace(/[{}]/g, '').split(/[/-]+/).filter(Boolean)
      .map((part, index) => (index === 0 ? part : part[0].toUpperCase() + part.slice(1))).join('')
    const operation: OpenApiOperation = {
      operationId: `${row.method.toLowerCase()}${slug[0].toUpperCase()}${slug.slice(1)}`,
      tags: [row.surface],
      ...(params.length > 0 ? { parameters: params } : {}),
      ...(row.input.json.endsWith('Schema')
        ? { requestBody: { required: true, content: { 'application/json': { schema: schemaRef(row.input.json) } } } }
        : {}),
      responses,
    }
    const method = row.method.toLowerCase() as 'get' | 'post' | 'put'
    paths[path] = { ...(paths[path] ?? {}), [method]: operation }
  }

  void SAFE_INT
  return { openapi: '3.1.0', info: { title: 'agent4novel API', version: '1.0.0' }, paths, components: { schemas } }
}

export function buildOpenApiDocument(): OpenApiDocument {
  return structuredClone(document) as OpenApiDocument
}
