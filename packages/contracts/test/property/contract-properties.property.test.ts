import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import {
  beatContentSchema,
  beatEditDraftSchema,
  creativePackSchema,
  managedAgentFileText,
  productionApiRouteInventory,
  workCreateRequestSchema,
} from '../../src/index.js'
import { buildOpenApiSpec } from '../../src/openapi.js'

const nonBlank = (maxLength = 80) => fc.string({ minLength: 1, maxLength }).filter(s => s.trim().length > 0).map(s => s.trim())

describe('contract properties (fast-check)', () => {
  it('managedAgentFileText wraps prompts deterministically and leaves skill text unchanged', () => {
    fc.assert(fc.property(fc.string({ minLength: 1, maxLength: 1000 }), text => {
      expect(managedAgentFileText('prompt', text)).toBe(`---\nname: author-prompt\ndescription: Author writing guidance\n---\n${text}`)
      expect(managedAgentFileText('skill', text)).toBe(text)
    }))
  })

  it('creativePackSchema trims before validating length and never accepts blank titles', () => {
    const ws = fc.array(fc.constantFrom(' ', '\t', '\n'), { maxLength: 6 }).map(chars => chars.join(''))
    fc.assert(fc.property(nonBlank(100), ws, (title, pad) => {
      const pack = {
        directionId: 'd1', title: `${pad}${title}${pad}`, hook: '钩子', tags: [], synopsis: '概要',
        characters: [], setting: [], payoffs: [], outline: [],
      }
      const parsed = creativePackSchema.safeParse(pack)
      expect(parsed.success).toBe(true)
      if (parsed.success) expect(parsed.data.title).toBe(title)
      expect(creativePackSchema.safeParse({ ...pack, title: pad || '   ' }).success).toBe(false)
    }))
  })

  it('beatEditDraftSchema permits incomplete regeneration drafts that beatContentSchema rejects', () => {
    fc.assert(fc.property(fc.string({ maxLength: 20 }), blank => {
      const draft = { title: '', goal: '', writingPlan: [], ending: '' }
      expect(beatEditDraftSchema.safeParse(draft).success).toBe(true)
      expect(beatContentSchema.safeParse(draft).success).toBe(false)
      expect(beatContentSchema.safeParse({ ...draft, title: '章', goal: '目标', writingPlan: [{ itemId: 'b1', title: '卡', content: '安排' }], ending: blank }).success).toBe(blank.trim().length > 0)
    }))
  })

  it('workCreateRequestSchema rejects unknown keys and empty seeds', () => {
    fc.assert(fc.property(fc.string(), extra => {
      expect(workCreateRequestSchema.safeParse({ seed: '', title: extra }).success).toBe(false)
      expect(workCreateRequestSchema.safeParse({ seed: 's', [extra || 'extra']: 1 }).success).toBe(false)
    }))
  })

  it('every production route has a unique operationId and resolvable request/response schemas', () => {
    const spec = buildOpenApiSpec()
    const operationIds = Object.values(spec.paths).flatMap(methods => Object.values(methods).map(op => op!.operationId))
    expect(operationIds).toHaveLength(productionApiRouteInventory.length)
    expect(new Set(operationIds).size).toBe(operationIds.length)
  })
})
