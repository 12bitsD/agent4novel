import document from '../openapi.json'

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

export function buildOpenApiDocument(): OpenApiDocument {
  return structuredClone(document) as OpenApiDocument
}
