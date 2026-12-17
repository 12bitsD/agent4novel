import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { buildOpenApiSpec } from '../src/openapi.js'

const outputPath = fileURLToPath(new URL('../openapi.json', import.meta.url))
const spec = buildOpenApiSpec()
writeFileSync(outputPath, `${JSON.stringify(spec, null, 2)}\n`)
console.log(`Wrote ${Object.keys(spec.components.schemas).length} schemas and ${Object.keys(spec.paths).length} paths to ${outputPath}`)
