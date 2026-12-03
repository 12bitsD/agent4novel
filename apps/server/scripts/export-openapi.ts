import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { zodSchema } from 'ai'
import { z } from 'zod'
import * as contracts from '@agent4novel/contracts'
import { productionApiRouteInventory, toOpenApiPath } from '@agent4novel/contracts'

const outputPath = fileURLToPath(new URL('../../../packages/contracts/openapi.json', import.meta.url))

function toJsonSchema(schema) {
  const converted = structuredClone(zodSchema(schema).jsonSchema)
  delete converted.$schema
  return converted
}

const schemas = {}
for (const [name, value] of Object.entries(contracts).sort(([a], [b]) => a.localeCompare(b))) {
  if (name.endsWith('Schema') && value instanceof z.ZodType) {
    schemas[name] = toJsonSchema(value)
  }
}

const schemaRef = name => {
  if (!schemas[name]) throw new Error(`route inventory references unknown schema: ${name}`)
  return { $ref: `#/components/schemas/${name}` }
}

const stringParam = (name, location, required) => ({
  name,
  in: location,
  required,
  schema: location === 'path' && (name === 'chapter' || name === 'version')
    ? { type: 'integer', minimum: 1 }
    : { type: 'string' },
})

function parametersFor(row) {
  const params = []
  for (const match of row.path.matchAll(/:([A-Za-z0-9_]+)/g)) {
    params.push(stringParam(match[1], 'path', true))
  }
  if (row.input.query === 'artifactId: string') {
    params.push(stringParam('artifactId', 'query', true))
  } else if (row.input.query === 'chapter?: string, after?: string') {
    params.push(stringParam('chapter', 'query', false), stringParam('after', 'query', false))
  } else if (row.input.query.endsWith('Schema')) {
    const querySchema = schemas[row.input.query]
    const required = new Set(querySchema.required ?? [])
    for (const [key, prop] of Object.entries(querySchema.properties ?? {})) {
      params.push({ name: key, in: 'query', required: required.has(key), schema: prop })
    }
  }
  return params
}

function operationIdFor(row) {
  const slug = toOpenApiPath(row.path)
    .replace(/^\/api\//, '')
    .replace(/[{}]/g, '')
    .split(/[/-]+/)
    .filter(Boolean)
    .map((part, index) => (index === 0 ? part : part[0].toUpperCase() + part.slice(1)))
    .join('')
  return `${row.method.toLowerCase()}${slug[0].toUpperCase()}${slug.slice(1)}`
}

const paths = {}
for (const row of productionApiRouteInventory) {
  const path = toOpenApiPath(row.path)
  const parameters = parametersFor(row)
  const responses = {}
  for (const status of row.success.statuses) {
    responses[String(status)] = {
      description: 'Success',
      content: { 'application/json': { schema: schemaRef(row.success.schema) } },
    }
  }
  for (const status of row.error.statuses) {
    responses[String(status)] = {
      description: 'Error',
      content: { 'application/json': { schema: schemaRef(row.error.schema) } },
    }
  }
  const operation = {
    operationId: operationIdFor(row),
    tags: [row.surface],
    ...(parameters.length > 0 ? { parameters } : {}),
    ...(row.input.json.endsWith('Schema')
      ? { requestBody: { required: true, content: { 'application/json': { schema: schemaRef(row.input.json) } } } }
      : {}),
    responses,
  }
  paths[path] = { ...(paths[path] ?? {}), [row.method.toLowerCase()]: operation }
}

const document = {
  openapi: '3.1.0',
  info: { title: 'agent4novel API', version: '1.0.0' },
  paths,
  components: { schemas },
}

writeFileSync(outputPath, `${JSON.stringify(document, null, 2)}\n`)
console.log(`Wrote ${Object.keys(schemas).length} schemas and ${productionApiRouteInventory.length} operations to ${outputPath}`)
