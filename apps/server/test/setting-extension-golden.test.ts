import { createHash } from 'node:crypto'
import { existsSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { JsonValue } from '@agent4novel/contracts'
import { createApp } from '../src/app.js'
import { approveSetting } from '../src/setting-review.js'
import { InMemoryStore } from '../src/store/in-memory-store.js'
import { Pipeline } from '../src/pipeline/pipeline.js'
import { consumeGuards } from '../src/pipeline/consume-guards.js'

const goldenPath = '/tmp/a4n-setting-extension-golden-r1.json'
const goldenSha256 = 'ad098a32a59010f4cb0aec5254ab9d099a4d189e0789f08e0ace309d06c9964e'
const headers = { 'Content-Type': 'application/json' }
const requestId = '22222222-2222-4222-8222-222222222222'
const staleRequestId = '33333333-3333-4333-8333-333333333333'
const unknownRequestId = '44444444-4444-4444-8444-444444444444'
const cancelledRequestId = '55555555-5555-4555-8555-555555555555'
const pathRequestId = '66666666-6666-4666-8666-666666666666'

const caption = { inputStage: '脑洞', summary: '提炼稿', elements: [{ kind: '设定', content: '雾城' }], gaps: [] }
const creative = { directions: [{ directionId: 'd1', title: '方向', hook: '钩子', tags: [], synopsis: '故事', characters: [], setting: [], payoffs: [], outline: [] }] }
const outline = { arcs: [1, 2, 3].map(i => ({ arcId: `a${i}`, title: '寻找', conflict: '失忆', development: '调查', resolution: '找回', segments: [1, 2].map(j => ({ segmentId: `s${i}-${j}`, title: '钟楼', summary: '调查', outcome: '线索' })) })) }
const setting = {
  overview: '雾中小镇的道路会随钟声改变。',
  world: [{ itemId: 'world-1', title: '小镇', content: '镇中心有一口旧钟。' }],
  characters: [{ itemId: 'character-1', title: '旅人', content: '旅人寻找自己的名字。' }],
  factions: [], relationships: [], extensions: [],
}

type GoldenRoute = { id: string; method: 'GET' | 'POST'; path: string; status: number; body: JsonValue }
type Golden = { goldenVersion: string; fixedPoint: string; routes: GoldenRoute[]; invariants: string[] }

function readGolden(): Golden {
  const source = readFileSync(goldenPath)
  expect(createHash('sha256').update(source).digest('hex')).toBe(goldenSha256)
  return JSON.parse(source.toString('utf8')) as Golden
}

function fixture() {
  const store = new InMemoryStore()
  const work = store.createWork({ seed: '雾中小镇' })
  for (const [kind, content] of [['caption', caption], ['creative', creative], ['outline', outline]] as const) {
    store.appendArtifact(work.id, kind, content)
    store.setStatus(work.id, kind, 'approved')
  }
  const pending = store.appendArtifact(work.id, 'setting', setting)
  approveSetting(store, work.id, { content: setting, expectedHeadVersion: pending.version })
  const pipeline = new Pipeline({ store, steps: new Map(), definition: [], consumeGuards, resolveConfig: () => ({}) })
  return { store, work, app: createApp({ store, pipeline, meta: { demo: true } }), base: { artifactId: pending.id, version: pending.version } }
}

function proposal(base: { artifactId: string; version: number }, id: string) {
  return { requestId: id, expectedBase: base, extension: { title: '补充规则', items: [{ title: '潮汐', content: '潮汐每天改变一次。' }] } }
}

function action(expectedBase: { artifactId: string; version: number }, id: string) {
  return { requestId: id, expectedBase }
}

function expectGoldenBody(expected: unknown, actual: unknown, workId: string, bindings = new Map<string, string>()): void {
  if (typeof expected === 'string') {
    if (expected === 'work-1') {
      expect(actual).toBe(workId)
      return
    }
    const placeholder = /^<([^>]+)>$/.exec(expected)?.[1]
    if (placeholder !== undefined) {
      expect(typeof actual).toBe('string')
      if (placeholder === 'timestamp') expect(actual).toMatch(/^\d{4}-\d{2}-\d{2}T/)
      else if (bindings.has(placeholder)) expect(actual).toBe(bindings.get(placeholder))
      else bindings.set(placeholder, String(actual))
      return
    }
    expect(actual).toBe(expected)
    return
  }
  if (Array.isArray(expected)) {
    expect(Array.isArray(actual)).toBe(true)
    if (!Array.isArray(actual)) return
    expect(actual).toHaveLength(expected.length)
    expected.forEach((value, index) => expectGoldenBody(value, actual[index], workId, bindings))
    return
  }
  if (expected !== null && typeof expected === 'object') {
    expect(actual).not.toBeNull()
    expect(typeof actual).toBe('object')
    if (actual === null || typeof actual !== 'object' || Array.isArray(actual)) return
    expect(Object.keys(actual).sort()).toEqual(Object.keys(expected).sort())
    for (const [key, value] of Object.entries(expected)) expectGoldenBody(value, actual[key as keyof typeof actual], workId, bindings)
    return
  }
  expect(actual).toBe(expected)
}

describe('immutable #17 setting-extension golden replay', () => {
  it.runIf(existsSync(goldenPath))('replays every protected vector without a second canonical write', async () => {
    const golden = readGolden()
    expect(golden.goldenVersion).toBe('#17-setting-extension-wire-golden-r1')
    expect(golden.routes.map(route => route.id)).toEqual([
      'get-invalid-request-id', 'propose-success', 'get-pending', 'approve-success', 'cancel-stale-pending', 'approve-stale-pending',
      'terminal-replay', 'get-unknown-none', 'propose-base-conflict', 'cancel-terminal-replay', 'propose-malformed-json',
      'approve-malformed-json', 'cancel-malformed-json', 'approve-path-body-mismatch', 'get-approved', 'get-cancelled',
      'approve-base-conflict', 'cancel-base-conflict', 'raw-body-limit', 'logical-limit',
    ])
    const f = fixture()
    const base = f.base
    const route = (id: string) => golden.routes.find(candidate => candidate.id === id)!
    const replay = async (id: string, path: string, init?: RequestInit) => {
      const response = await f.app.request(path, init)
      expect(response.status).toBe(route(id).status)
      expectGoldenBody(route(id).body, await response.json(), f.work.id)
      return response
    }
    const post = (path: string, body: string) => ({ method: 'POST', headers, body })
    const wrongBase = { artifactId: 'artifact-wrong', version: 999 }
    const primaryPath = `/api/works/${f.work.id}/setting-extensions/${requestId}`
    const stalePath = `/api/works/${f.work.id}/setting-extensions/${staleRequestId}`
    const cancelledPath = `/api/works/${f.work.id}/setting-extensions/${cancelledRequestId}`

    await replay('get-invalid-request-id', `/api/works/${f.work.id}/setting-extensions/not-a-uuid`)
    await replay('propose-success', `/api/works/${f.work.id}/setting-extensions`, post(`/`, JSON.stringify(proposal(base, requestId))))
    await replay('get-pending', primaryPath)
    await f.app.request(`/api/works/${f.work.id}/setting-extensions`, post('/', JSON.stringify(proposal(base, staleRequestId))))
    await f.app.request(`/api/works/${f.work.id}/setting-extensions`, post('/', JSON.stringify(proposal(base, cancelledRequestId))))
    const primaryApproval = await replay('approve-success', `${primaryPath}/approve`, post('/', JSON.stringify(action(base, requestId))))
    const settingCountAfterApproval = f.store.getWork(f.work.id)!.artifacts.filter(artifact => artifact.kind === 'setting').length
    await replay('cancel-stale-pending', `${stalePath}/cancel`, post('/', JSON.stringify(action(base, staleRequestId))))
    await replay('approve-stale-pending', `${stalePath}/approve`, post('/', JSON.stringify(action(wrongBase, staleRequestId))))
    await replay('terminal-replay', `${primaryPath}/approve`, post('/', JSON.stringify(action(base, requestId))))
    expect(f.store.getWork(f.work.id)!.artifacts.filter(artifact => artifact.kind === 'setting')).toHaveLength(settingCountAfterApproval)
    await replay('get-unknown-none', `/api/works/${f.work.id}/setting-extensions/${unknownRequestId}`)
    await replay('propose-base-conflict', `/api/works/${f.work.id}/setting-extensions`, post('/', JSON.stringify(proposal(base, '77777777-7777-4777-8777-777777777777'))))
    await replay('cancel-terminal-replay', `${cancelledPath}/cancel`, post('/', JSON.stringify(action(base, cancelledRequestId))))
    await replay('propose-malformed-json', `/api/works/${f.work.id}/setting-extensions`, post('/', '{'))
    await replay('approve-malformed-json', `${primaryPath}/approve`, post('/', '{'))
    await replay('cancel-malformed-json', `${primaryPath}/cancel`, post('/', '{'))
    await replay('approve-path-body-mismatch', `/api/works/${f.work.id}/setting-extensions/${pathRequestId}/approve`, post('/', JSON.stringify(action(base, requestId))))
    await replay('get-approved', primaryPath)
    await replay('get-cancelled', cancelledPath)
    await replay('approve-base-conflict', `${primaryPath}/approve`, post('/', JSON.stringify(action(wrongBase, requestId))))
    await replay('cancel-base-conflict', `${cancelledPath}/cancel`, post('/', JSON.stringify(action(wrongBase, cancelledRequestId))))
    await replay('raw-body-limit', `/api/works/${f.work.id}/setting-extensions`, post('/', ' '.repeat(2 * 1024 * 1024 + 1)))
    const oversizedTitle = 'x'.repeat(257)
    await replay('logical-limit', `/api/works/${f.work.id}/setting-extensions`, post('/', JSON.stringify({ ...proposal(base, '88888888-8888-4888-8888-888888888888'), extension: { title: oversizedTitle, items: [{ title: '潮汐', content: '潮汐每天改变一次。' }] } })))
    expect(primaryApproval.status).toBe(200)
    expect(golden.invariants).toHaveLength(12)
  })
})
