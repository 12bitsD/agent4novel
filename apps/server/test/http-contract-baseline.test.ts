import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { createProductionApp } from '../src/runtime/production-app.js'
import { SqliteStore } from '../src/store/sqlite-store.js'
// @ts-expect-error plain ESM black-box contract suite shared with Python server verification
import { runHttpContractSuite } from '../../scripts/http-contract-suite.mjs'

const dirs: string[] = []
afterEach(() => dirs.splice(0).forEach(dir => rmSync(dir, { recursive: true, force: true })))

describe('language-agnostic HTTP contract baseline (TS production assembly)', () => {
  it('passes all 33-route black-box scenarios and error envelopes', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'a4n-http-contract-'))
    dirs.push(dir)
    const store = new SqliteStore(join(dir, 'agent4novel.sqlite'))
    try {
      const { app } = createProductionApp(store, undefined, dir)
      const fetchLike = (input: string | URL, init?: RequestInit) => {
        const url = new URL(String(input), 'http://contract.local')
        return app.request(url.pathname + url.search, init)
      }
      const result = await runHttpContractSuite(fetchLike)
      expect(result.covered.size).toBe(33)
      expect(result.assertions).toBeGreaterThan(60)
    } finally {
      store.close()
    }
  }, 30_000)
})
