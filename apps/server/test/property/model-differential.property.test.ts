import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import * as fc from 'fast-check'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import type { ArtifactKind } from '@agent4novel/contracts'
import { createProductionApp } from '../../src/runtime/production-app.js'
import { SqliteStore } from '../../src/store/sqlite-store.js'
import { Pipeline, type ArtifactStep } from '../../src/pipeline/pipeline.js'
import { consumeGuards } from '../../src/pipeline/consume-guards.js'
import { saveProse, approveProse } from '../../src/prose-review.js'
import {
  createFakeBeatStep,
  createFakeCaptionStep,
  createFakeCreativeStep,
  createFakeOutlineStep,
  createFakeProseStep,
  createFakeSettingStep,
} from '../../src/steps/fake-step.js'

const repoRoot = fileURLToPath(new URL('../../../../', import.meta.url))
const REQ_UUID = '11111111-1111-4111-8111-111111111111'
type Frontier = 'initial' | 'prose-pending' | 'extension-proposed'
type Command = [string, ...unknown[]]

let oracleProcess: ChildProcessWithoutNullStreams
let stdoutBuffer = ''
const pendingOracle = new Set<(line: string) => void>()

beforeAll(() => {
  oracleProcess = spawn('python3', ['-m', 'formal.model_check', '--stdio'], { cwd: repoRoot, stdio: ['pipe', 'pipe', 'pipe'] })
  oracleProcess.stdout.on('data', chunk => {
    stdoutBuffer += String(chunk)
    let newline = stdoutBuffer.indexOf('\n')
    while (newline >= 0) {
      const line = stdoutBuffer.slice(0, newline)
      stdoutBuffer = stdoutBuffer.slice(newline + 1)
      const resolve = pendingOracle.values().next().value
      if (resolve) { pendingOracle.delete(resolve); resolve(line) }
      newline = stdoutBuffer.indexOf('\n')
    }
  })
})

afterAll(() => { oracleProcess?.kill('SIGTERM') })
const dirs: string[] = []
afterEach(() => dirs.splice(0).forEach(dir => rmSync(dir, { recursive: true, force: true })))

function askOracle(frontier: Frontier, commands: Command[]): Promise<Array<{ outcome: string; heads: Record<string, [number, string]> }>> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('oracle timeout')), 10_000)
    pendingOracle.add(line => { clearTimeout(timer); resolve(JSON.parse(line).steps) })
    oracleProcess.stdin.write(`${JSON.stringify({ frontier, commands })}\n`)
  })
}

async function http(app: { request: (path: string, init?: RequestInit) => Promise<Response> | Response }, method: string, path: string, body?: unknown) {
  const res = await app.request(path, {
    method,
    ...(body === undefined ? {} : { headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }),
  })
  const json = await res.json() as Record<string, unknown>
  return { status: res.status, json }
}

type SeedArtifact = {
  kind: string
  chapter?: number
  id: string
  version: number
  content: { directions?: Array<{ directionId: string }> } & Record<string, unknown>
}

async function seedFrontier(app: ReturnType<typeof createProductionApp>['app'], store: SqliteStore, workId: string, frontier: Frontier) {
  if (frontier === 'initial') return
  const base = `/api/works/${workId}`
  const readArtifacts = async () => ((await (await app.request(base)).json()) as { artifacts: SeedArtifact[] }).artifacts
  await http(app, 'POST', `${base}/advance`, {})
  const creative = (await readArtifacts()).find(a => a.kind === 'creative')!
  await http(app, 'POST', `${base}/artifacts/creative/select`, { directionId: creative.content.directions![0]!.directionId, expectedHeadVersion: creative.version })
  await http(app, 'POST', `${base}/advance`, {})
  const outline = (await readArtifacts()).find(a => a.kind === 'outline')!
  await http(app, 'POST', `${base}/artifacts/outline/approve`, { expectedArtifactId: outline.id, expectedHeadVersion: outline.version })
  await http(app, 'POST', `${base}/advance`, {})
  const setting = (await readArtifacts()).find(a => a.kind === 'setting')!
  await http(app, 'POST', `${base}/artifacts/setting/approve`, { content: setting.content, expectedHeadVersion: setting.version })
  if (frontier === 'extension-proposed') {
    await http(app, 'POST', `${base}/setting-extensions`, {
      requestId: REQ_UUID,
      expectedBase: { artifactId: setting.id, version: setting.version },
      extension: { title: '补充设定', items: [{ title: '旧桥规则', content: '新设定：雨夜旧桥' }] },
    })
    void store
    return
  }
  await http(app, 'POST', `${base}/advance`, {})
  const beat = (await readArtifacts()).find(a => a.kind === 'beat' && a.chapter === 1)!
  await http(app, 'POST', `${base}/artifacts/beat/approve`, { chapter: 1, expectedArtifactId: beat.id, expectedHeadVersion: beat.version, content: beat.content })
  await http(app, 'POST', `${base}/advance`, {})
}

function realHeads(store: SqliteStore, workId: string): Record<string, [number, string]> {
  const work = store.getWork(workId)!
  const heads: Record<string, [number, string]> = {}
  for (const artifact of work.artifacts) heads[artifact.kind] = [artifact.version, artifact.humanStatus]
  return heads
}

async function executeReal(app: ReturnType<typeof createProductionApp>['app'], store: SqliteStore, workId: string, command: Command): Promise<string> {
  const base = `/api/works/${workId}`
  const work = store.getWork(workId)!
  const head = (kind: string, chapter?: number) => work.artifacts.find(a => a.kind === kind && a.chapter === chapter)
  const [op, kindOrId, arg2, arg3, arg4] = command

  const realId = (requested: unknown, actualId: string | undefined) => (requested === '*' ? actualId ?? 'missing' : String(requested))

  const fallbackSetting = { overview: '概要', world: [{ title: '世界', content: '规则' }], characters: [{ title: '主角', content: '成长' }], factions: [], relationships: [], extensions: [] }
  const fallbackBeat = { title: '章纲', goal: '目标', writingPlan: [{ title: '安排', content: '内容' }], ending: '落点' }
  const fallbackCreative = { directions: [{ directionId: 'missing', title: '方向', hook: '钩子', tags: [], synopsis: '概要', characters: [], setting: [], payoffs: [], outline: [] }] }

  if (op === 'finalize') {
    const kind = kindOrId as ArtifactKind
    const target = head(kind, kind === 'beat' || kind === 'prose' ? 1 : undefined)
    const expectedId = realId(arg2, target?.id)
    if (kind === 'outline') {
      const res = await http(app, 'POST', `${base}/artifacts/outline/approve`, { expectedArtifactId: expectedId, expectedHeadVersion: arg3 })
      return res.status === 200 ? 'ok' : String(res.json.code)
    }
    if (kind === 'setting') {
      const res = await http(app, 'POST', `${base}/artifacts/setting/approve`, { content: target?.content ?? fallbackSetting, expectedHeadVersion: arg3 })
      return res.status === 200 ? 'ok' : String(res.json.code)
    }
    if (kind === 'beat') {
      const res = await http(app, 'POST', `${base}/artifacts/beat/approve`, { chapter: 1, expectedArtifactId: expectedId, expectedHeadVersion: arg3, content: target?.content ?? fallbackBeat })
      return res.status === 200 ? 'ok' : String(res.json.code)
    }
    const res = await http(app, 'POST', `${base}/artifacts/prose/approve`, { chapter: 1, expectedArtifactId: expectedId, expectedHeadVersion: arg3, content: { text: arg4 ? '正文非空内容' : '  ' } })
    return res.status === 200 ? 'ok' : String(res.json.code)
  }

  if (op === 'save_prose') {
    const target = head('prose', 1)
    const res = await http(app, 'POST', `${base}/artifacts/prose/save`, {
      chapter: 1,
      expectedArtifactId: realId(kindOrId, target?.id),
      expectedHeadVersion: arg2,
      expectedHumanStatus: arg3,
      content: { text: arg4 ? '编辑后的正文' : '' },
    })
    return res.status === 200 ? 'ok' : String(res.json.code)
  }

  if (op === 'select_creative') {
    const target = head('creative')
    const res = await http(app, 'POST', `${base}/artifacts/creative/select`, {
      directionId: (target?.content as { directions: Array<{ directionId: string }> } | undefined)?.directions[0]?.directionId ?? 'missing',
      expectedHeadVersion: kindOrId,
    })
    return res.status === 200 ? 'ok' : String(res.json.code)
  }

  if (op === 'save_creative_draft') {
    const target = head('creative')
    const res = await http(app, 'PUT', `${base}/artifacts/creative`, { content: target?.content ?? fallbackCreative, expectedHeadVersion: kindOrId })
    return res.status === 200 ? 'ok' : String(res.json.code)
  }

  if (op === 'generic_set_status') {
    const kind = kindOrId as ArtifactKind
    const res = await http(app, 'POST', `${base}/approve`, { kind, ...(kind === 'beat' || kind === 'prose' ? { chapter: 1 } : {}) })
    return res.status === 200 ? 'ok' : String(res.json.code)
  }

  if (op === 'propose_extension') {
    const setting = head('setting')
    const res = await http(app, 'POST', `${base}/setting-extensions`, {
      requestId: REQ_UUID,
      expectedBase: { artifactId: setting?.id ?? 'missing', version: arg3 === '*' ? setting?.version ?? 1 : arg3 },
      extension: { title: '补充设定', items: [{ title: '旧桥规则', content: String(arg2) }] },
    })
    return res.status === 201 || res.status === 200 ? 'ok' : String(res.json.code)
  }

  if (op === 'approve_extension') {
    const resourceRes = await app.request(`${base}/setting-extensions/${REQ_UUID}`)
    if (resourceRes.status === 404) return 'setting-extension-not-found'
    const resource = await resourceRes.json() as { base?: { artifactId: string; version: number } | null }
    const expectedBase = resource.base ?? { artifactId: 'missing', version: 1 }
    const res = await http(app, 'POST', `${base}/setting-extensions/${REQ_UUID}/approve`, { requestId: REQ_UUID, expectedBase })
    return res.status === 200 ? 'ok' : String(res.json.code)
  }

  throw new Error(`unhandled command ${JSON.stringify(command)}`)
}

const idArb = fc.constantFrom('*', '*', '*', 'wrong-id')
const commandArb: fc.Arbitrary<Command> = fc.oneof(
  fc.tuple(fc.constant('finalize'), fc.constantFrom('outline', 'setting', 'beat', 'prose'), idArb, fc.integer({ min: 1, max: 3 }), fc.boolean()),
  fc.tuple(fc.constant('save_prose'), idArb, fc.integer({ min: 1, max: 3 }), fc.constantFrom('pending', 'approved'), fc.boolean()),
  fc.tuple(fc.constant('select_creative'), fc.integer({ min: 1, max: 3 })),
  fc.tuple(fc.constant('save_creative_draft'), fc.integer({ min: 1, max: 3 })),
  fc.tuple(fc.constant('generic_set_status'), fc.constantFrom('setting', 'beat', 'prose'), fc.constant('approved')),
  fc.tuple(fc.constant('propose_extension'), fc.constant('req-1'), fc.constantFrom('新设定：雨夜旧桥', '冲突设定文本'), fc.constantFrom('*', 1, 2, 3)),
  fc.tuple(fc.constant('approve_extension'), fc.constant('req-1')),
)

describe('differential property: verified Python ReferenceModel vs real TS production stack', () => {
  it('matches outcome codes and head versions/statuses across arbitrary command sequences', async () => {
    await fc.assert(fc.asyncProperty(
      fc.constantFrom<Frontier>('initial', 'prose-pending', 'extension-proposed'),
      fc.array(commandArb, { minLength: 1, maxLength: 12 }),
      async (frontier, commands) => {
        const expectedSteps = await askOracle(frontier, commands)
        const dir = mkdtempSync(join(tmpdir(), 'a4n-diff-'))
        dirs.push(dir)
        const store = new SqliteStore(join(dir, 'agent4novel.sqlite'))
        try {
          const { app } = createProductionApp(store, undefined, dir)
          const work = await (await app.request('/api/works', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ seed: '差分测试作品' }) })).json() as { id: string }
          await seedFrontier(app, store, work.id, frontier)
          for (let i = 0; i < commands.length; i += 1) {
            const actualOutcome = await executeReal(app, store, work.id, commands[i]!)
            expect({ step: i, command: commands[i], outcome: actualOutcome }).toEqual({ step: i, command: commands[i], outcome: expectedSteps[i]!.outcome })
            expect(realHeads(store, work.id)).toEqual(expectedSteps[i]!.heads)
          }
        } finally {
          store.close()
        }
      },
    ), { numRuns: 35 })
  }, 60_000)

  it('rejects in-flight prose regeneration commit when a concurrent save or approve advances the head, and releases the lock', async () => {
    await fc.assert(fc.asyncProperty(fc.constantFrom<'save' | 'approve'>('save', 'approve'), async interleaving => {
      const dir = mkdtempSync(join(tmpdir(), 'a4n-race-prop-'))
      dirs.push(dir)
      const store = new SqliteStore(join(dir, 'agent4novel.sqlite'))
      try {
        const { app } = createProductionApp(store, undefined, dir)
        const work = await (await app.request('/api/works', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ seed: '并发交错' }) })).json() as { id: string }
        await seedFrontier(app, store, work.id, 'prose-pending')
        const baseline = store.getWork(work.id)!.artifacts.find(a => a.kind === 'prose' && a.chapter === 1)!

        let release!: () => void
        const gate = new Promise<void>(resolve => { release = resolve })
        const blockingStep: ArtifactStep = {
          ...createFakeProseStep(),
          async run(input, config) { await gate; return createFakeProseStep().run(input, config) },
        }
        const pipeline = new Pipeline({
          store,
          steps: new Map<string, ArtifactStep>([
            ['caption', createFakeCaptionStep()],
            ['creative', createFakeCreativeStep()],
            ['outline', createFakeOutlineStep()],
            ['setting', createFakeSettingStep()],
            ['beat', createFakeBeatStep()],
            ['prose', blockingStep],
          ]),
          definition: [
            { stepId: 'caption', outputKind: 'caption' },
            { stepId: 'creative', outputKind: 'creative', consumes: ['caption'], gateAfter: { kind: 'creative' } },
            { stepId: 'outline', outputKind: 'outline', consumes: ['creative'], gateAfter: { kind: 'outline' } },
            { stepId: 'setting', outputKind: 'setting', consumes: ['caption', 'creative', 'outline'], gateAfter: { kind: 'setting' } },
            { stepId: 'beat', outputKind: 'beat', chapter: 1, consumes: ['outline', 'setting'], gateAfter: { kind: 'beat', chapter: 1 } },
            { stepId: 'prose', outputKind: 'prose', chapter: 1, consumes: ['beat', 'setting'], gateAfter: { kind: 'prose', chapter: 1 } },
          ],
          repeatChapters: true,
          resolveConfig: () => ({}),
          consumeGuards,
        })

        const inflight = pipeline.regenerateProse(work.id, {
          chapter: 1,
          expectedArtifactId: baseline.id,
          expectedHeadVersion: baseline.version,
          content: baseline.content as { text: string },
          instructions: '重写',
        })
        await new Promise(resolve => setTimeout(resolve, 10))

        if (interleaving === 'save') {
          await saveProse(store, work.id, { chapter: 1, expectedArtifactId: baseline.id, expectedHeadVersion: baseline.version, expectedHumanStatus: 'pending', content: { text: '并发保存的新草稿' } })
        } else {
          await approveProse(store, work.id, { chapter: 1, expectedArtifactId: baseline.id, expectedHeadVersion: baseline.version, content: { text: '并发通过的正文' } })
        }
        release()
        await expect(inflight).rejects.toMatchObject({ command: { writeOutcome: 'not-committed', failureStage: 'commit' } })
        const after = store.getWork(work.id)!.artifacts.find(a => a.kind === 'prose' && a.chapter === 1)!
        expect(after.version).toBe(interleaving === 'save' ? 2 : 1)
        expect(after.humanStatus).toBe(interleaving === 'save' ? 'pending' : 'approved')
        expect(after.content).toEqual({ text: interleaving === 'save' ? '并发保存的新草稿' : '并发通过的正文' })
      } finally {
        store.close()
      }
    }), { numRuns: 10 })
  }, 15_000)
})
