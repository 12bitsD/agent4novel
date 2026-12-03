import { mkdtempSync, mkdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { Hono } from 'hono'
import * as fc from 'fast-check'
import { afterEach, describe, expect, it } from 'vitest'
import { managedAgentFileText, seedCharBudget, type BeatContent, type BeatEditDraft } from '@agent4novel/contracts'
import { assignBeatIds } from '../../src/beat-content.js'
import { truncateSeed } from '../../src/steps/llm-call.js'
import { formatValidationIssues } from '../../src/routes/validation-issues.js'
import { staticWeb } from '../../src/runtime/static-web.js'

const dirs: string[] = []
afterEach(() => dirs.splice(0).forEach(dir => rmSync(dir, { recursive: true, force: true })))

const nonEmptyText = (maxLength = 80) => fc.string({ minLength: 1, maxLength }).filter(s => s.trim().length > 0).map(s => s.trim())

describe('historical bug properties: pure functions and static boundary', () => {
  it('truncateSeed always returns an idempotent prefix within the UTF-16 budget', () => {
    fc.assert(fc.property(fc.string(), seed => {
      const truncated = truncateSeed(seed)
      expect(truncated.length).toBeLessThanOrEqual(seedCharBudget)
      expect(seed.startsWith(truncated)).toBe(true)
      expect(truncateSeed(truncated)).toBe(truncated)
      if (seed.length <= seedCharBudget) expect(truncated).toBe(seed)
    }))
  })

  it('formatValidationIssues caps at 128, reports exact pre-truncation count, and strips raw messages', () => {
    fc.assert(fc.property(fc.integer({ min: 0, max: 400 }), fc.string({ minLength: 1 }), (count, secretMessage) => {
      const raw = Array.from({ length: count }, (_, i) => ({ code: 'custom' as const, path: ['field', i], message: `${secretMessage}-${i}` }))
      const formatted = formatValidationIssues(raw)
      const issues = formatted.issues ?? []
      expect(issues).toHaveLength(Math.min(count, 128))
      expect(formatted.issueCount).toBe(count > 128 ? count : undefined)
      expect(formatted.issuesTruncated).toBe(count > 128 ? true : undefined)
      for (const issue of issues) expect(issue.message).toBe('invalid field')
    }))
  })

  it('assignBeatIds preserves baseline IDs and injects collision-free IDs for new cards', () => {
    const cardArb = fc.record({ title: nonEmptyText(40), content: nonEmptyText(200) })
    fc.assert(fc.property(fc.array(cardArb, { minLength: 1, maxLength: 8 }), fc.array(cardArb, { minLength: 0, maxLength: 4 }), (initial, added) => {
      const baseline: BeatContent = assignBeatIds({ title: '章', goal: '目标', writingPlan: initial, ending: '落点' })
      const kept = baseline.writingPlan.map(item => ({ title: item.title, content: item.content, itemId: item.itemId }))
      const draft: BeatEditDraft = { title: baseline.title, goal: baseline.goal, writingPlan: [...added, ...kept], ending: baseline.ending }
      const assigned = assignBeatIds(draft, baseline)
      const ids = assigned.writingPlan.map(item => item.itemId)
      expect(new Set(ids).size).toBe(ids.length)
      expect(assigned.writingPlan.slice(added.length).map(item => item.itemId)).toEqual(kept.map(item => item.itemId))
    }))
  })

  it('assignBeatIds rejects any forged or duplicated card identity', () => {
    const baseline = assignBeatIds({ title: '章', goal: '目标', writingPlan: [{ title: 'A', content: '甲' }, { title: 'B', content: '乙' }], ending: '落点' })
    fc.assert(fc.property(fc.constantFrom('duplicate', 'forged'), fc.string({ minLength: 1, maxLength: 40 }), (mode, forged) => {
      const [first, second] = baseline.writingPlan
      const draft: BeatEditDraft = {
        title: baseline.title,
        goal: baseline.goal,
        ending: baseline.ending,
        writingPlan: mode === 'duplicate'
          ? [{ title: 'A', content: '甲', itemId: first.itemId }, { title: 'B', content: '乙', itemId: first.itemId }]
          : [{ title: 'A', content: '甲', itemId: forged === first.itemId || forged === second.itemId ? `${forged}-x` : forged }, { title: 'B', content: '乙', itemId: second.itemId }],
      }
      expect(() => assignBeatIds(draft, baseline)).toThrow()
    }))
  })

  it('managedAgentFileText wraps prompts deterministically and leaves skill text unchanged', () => {
    fc.assert(fc.property(fc.string({ minLength: 1, maxLength: 1000 }), text => {
      expect(managedAgentFileText('prompt', text)).toBe(`---\nname: author-prompt\ndescription: Author writing guidance\n---\n${text}`)
      expect(managedAgentFileText('skill', text)).toBe(text)
    }))
  })

  it('staticWeb never serves outside/hidden/api paths and sets cache headers strictly by fingerprint', async () => {
    const root = mkdtempSync(join(tmpdir(), 'a4n-static-prop-'))
    const outside = mkdtempSync(join(tmpdir(), 'a4n-static-outside-'))
    dirs.push(root, outside)
    mkdirSync(join(root, 'assets'), { recursive: true })
    writeFileSync(join(root, 'index.html'), '<div id="root"></div>')
    writeFileSync(join(outside, 'secret.txt'), 'OUTSIDE_SECRET')
    symlinkSync(join(outside, 'secret.txt'), join(root, 'leak.txt'))

    const app = new Hono()
    app.use('*', staticWeb(root))
    app.notFound(c => c.json({ code: 'not-found' }, 404))

    const hashArb = fc.stringMatching(/^[A-Za-z0-9_-]{1,20}$/)
    const suspiciousArb = fc.oneof(
      fc.string({ minLength: 1, maxLength: 30 }).map(s => `/${s}`),
      fc.constantFrom('/leak.txt', '/../secret.txt', '/%2e%2e/secret.txt', '/.env.local', '/api/health', '/a\\b', '/%2fetc%2fpasswd', '/assets/../leak.txt'),
    )

    await fc.assert(fc.asyncProperty(hashArb, fc.boolean(), suspiciousArb, async (hash, longEnough, suspicious) => {
      const fingerprint = longEnough ? hash.padEnd(8, 'a') : hash.slice(0, 7)
      const assetName = `app-${fingerprint}.js`
      writeFileSync(join(root, 'assets', assetName), 'console.log(1)')
      const assetRes = await app.request(`/assets/${assetName}`)
      expect(assetRes.status).toBe(200)
      if (longEnough) expect(assetRes.headers.get('cache-control')).toBe('public, max-age=31536000, immutable')
      else expect(assetRes.headers.get('cache-control')).toBeNull()

      const res = await app.request(encodeURI(suspicious).replace(/%/g, '%'))
      expect(res.status).not.toBe(500)
      const body = await res.text()
      expect(body).not.toContain('OUTSIDE_SECRET')
      if (suspicious === '/leak.txt' || suspicious.includes('.env') || suspicious.startsWith('/api')) {
        expect(res.status).toBe(404)
      }
    }), { numRuns: 120 })
  })
})
