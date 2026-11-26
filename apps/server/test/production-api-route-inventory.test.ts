import { mkdtempSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { afterEach, describe, expect, it } from 'vitest'
import { SqliteStore } from '../src/store/sqlite-store.js'
import { createProductionApp } from '../src/runtime/production-app.js'
import { productionApiRouteInventory } from './production-api-route-inventory.js'

const temporaryDirectories: string[] = []
afterEach(() => temporaryDirectories.splice(0).forEach(dir => rmSync(dir, { recursive: true, force: true })) )

const key = (method: string, path: string) => `${method} ${path}`

describe('production API route inventory', () => {
  it('keeps the independent 33-row manifest unique and complete', () => {
    expect(productionApiRouteInventory).toHaveLength(33)
    const keys = productionApiRouteInventory.map(row => key(row.method, row.path))
    expect(new Set(keys).size).toBe(keys.length)
    const inputSchemas = new Set(['—', 'workCreateRequestSchema', 'creativeDraftRequestSchema', 'selectCreativeRequestSchema',
      'creativeRegenerateRequestSchema', 'outlineDraftRequestSchema', 'outlineApprovalRequestSchema', 'settingApproveRequestSchema',
      'startChapterRequestSchema', 'diagnosticQuerySchema', 'approveRequestSchema', 'artifactId: string', 'beatApproveRequestSchema',
      'beatRegenerateRequestSchema', 'beatVariantSelectionRequestSchema', 'proseApproveRequestSchema', 'proseRegenerateRequestSchema',
      'proseSaveRequestSchema', 'authorConfigSaveSchema', 'agentFileUploadSchema', 'badExampleRequestSchema',
      'chapter?: string, after?: string', 'settingExtensionProposeRequestSchema', 'settingExtensionActionRequestSchema'])
    const successSchemas = new Set(['appConfigSchema', 'healthSchema', 'workListResponseSchema', 'workSchema', 'workViewSchema',
      'artifactSchema', 'outlineApprovalResponseSchema', 'settingApproveResponseSchema', 'advanceOutcomeDtoSchema',
      'diagnosticResponseSchema', 'pipelineStateSchema', 'beatCommandResponseSchema', 'beatVariantSelectionResponseSchema',
      'proseCommandResponseSchema', 'authorConfigViewSchema', 'authorConfigReceiptSchema', 'agentFileSchema', 'agentFileReadSchema',
      'badExampleSchema', 'badExamplePageSchema', 'settingExtensionResourceSchema', 'settingExtensionReceiptSchema'])
    const errorSchemas = new Set(['apiErrorSchema', 'httpErrorSchema', 'beatCommandErrorSchema', 'proseCommandErrorSchema'])
    for (const row of productionApiRouteInventory) {
      expect(inputSchemas.has(row.input.json) || row.input.json.includes('string')).toBe(true)
      expect(successSchemas.has(row.success.schema)).toBe(true)
      expect(errorSchemas.has(row.error.schema)).toBe(true)
      expect(row.surface).toMatch(/^(web\+cli|cli|rest-agent-only)$/)
      expect(row.success.statuses.length).toBeGreaterThan(0)
      expect(row.error.statuses.length).toBeGreaterThan(0)
    }
  })

  it('mounts every manifest row in the real persistent production assembly', () => {
    const dir = mkdtempSync(join(tmpdir(), 'a4n-route-inventory-'))
    temporaryDirectories.push(dir)
    const store = new SqliteStore(join(dir, 'agent4novel.sqlite'))
    try {
      const app = createProductionApp(store, undefined, dir).app
      const actual = new Set(app.routes
        .filter(route => route.method !== 'ALL')
        .map(route => key(route.method, route.path)))
      const expected = new Set(productionApiRouteInventory.map(row => key(row.method, row.path)))
      expect(actual).toEqual(expected)
    } finally {
      store.close()
    }
  })
})
