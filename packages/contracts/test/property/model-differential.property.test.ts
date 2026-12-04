import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import * as fc from 'fast-check'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { startPythonServer } from '../../../../scripts/python-test-server.mjs'

const repoRoot = fileURLToPath(new URL('../../../../', import.meta.url))
const REQ_UUID = '11111111-1111-4111-8111-111111111111'
type Frontier = 'initial' | 'prose-pending' | 'extension-proposed' | 'chapter1-approved'
type Command = [string, ...unknown[]]
type Artifact = {
  id: string
  kind: string
  chapter?: number
  version: number
  humanStatus: string
  content: { directions?: Array<{ directionId: string }> } & Record<string, unknown>
}

type JsonBody = Record<string, unknown>

let oracle: ChildProcessWithoutNullStreams
let server: Awaited<ReturnType<typeof startPythonServer>>
let buffer = ''
const waiters = new Set<(line: string) => void>()

beforeAll(async () => {
  server = await startPythonServer()
  oracle = spawn('python3', ['-m', 'formal.model_check', '--stdio'], { cwd: repoRoot, stdio: ['pipe', 'pipe', 'pipe'] })
  oracle.stdout.on('data', chunk => {
    buffer += String(chunk)
    let idx = buffer.indexOf('\n')
    while (idx >= 0) {
      const line = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 1)
      const resolve = waiters.values().next().value
      if (resolve) { waiters.delete(resolve); resolve(line) }
      idx = buffer.indexOf('\n')
    }
  })
}, 30_000)

afterAll(async () => {
  oracle?.kill('SIGTERM')
  await server?.stop()
})

function askOracle(frontier: Frontier, commands: Command[]): Promise<Array<{ outcome: string; heads: Record<string, [number, string]> }>> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('oracle timeout')), 10_000)
    waiters.add(line => { clearTimeout(timer); resolve(JSON.parse(line).steps) })
    oracle.stdin.write(`${JSON.stringify({ frontier, commands })}\n`)
  })
}

async function http(method: string, path: string, body?: unknown) {
  const res = await fetch(`${server.url}${path}`, {
    method,
    ...(body === undefined ? {} : { headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }),
  })
  const json = await res.json() as JsonBody
  return { status: res.status, json }
}

async function artifacts(workId: string): Promise<Artifact[]> {
  const res = await http('GET', `/api/works/${workId}`)
  return res.json.artifacts as Artifact[]
}

function headList(list: Artifact[], kind: string, chapter?: number) {
  return list.find(a => a.kind === kind && a.chapter === chapter)
}

async function seedFrontier(workId: string, frontier: Frontier) {
  if (frontier === 'initial') return
  const base = `/api/works/${workId}`
  await http('POST', `${base}/advance`, {})
  const creative = headList(await artifacts(workId), 'creative')!
  await http('POST', `${base}/artifacts/creative/select`, { directionId: creative.content.directions![0]!.directionId, expectedHeadVersion: creative.version })
  await http('POST', `${base}/advance`, {})
  const outline = headList(await artifacts(workId), 'outline')!
  await http('POST', `${base}/artifacts/outline/approve`, { expectedArtifactId: outline.id, expectedHeadVersion: outline.version })
  await http('POST', `${base}/advance`, {})
  const setting = headList(await artifacts(workId), 'setting')!
  await http('POST', `${base}/artifacts/setting/approve`, { content: setting.content, expectedHeadVersion: setting.version })
  if (frontier === 'extension-proposed') {
    const res = await http('POST', `${base}/setting-extensions`, {
      requestId: REQ_UUID,
      expectedBase: { artifactId: setting.id, version: setting.version },
      extension: { title: '补充设定', items: [{ title: '旧桥规则', content: '新设定：雨夜旧桥' }] },
    })
    expect(res.status).toBe(201)
    return setting.id
  }
  await http('POST', `${base}/advance`, {})
  const beat = headList(await artifacts(workId), 'beat', 1)!
  await http('POST', `${base}/artifacts/beat/approve`, { chapter: 1, expectedArtifactId: beat.id, expectedHeadVersion: beat.version, content: beat.content })
  await http('POST', `${base}/advance`, {})
  if (frontier === 'chapter1-approved') {
    const prose = headList(await artifacts(workId), 'prose', 1)!
    await http('POST', `${base}/artifacts/prose/approve`, { chapter: 1, expectedArtifactId: prose.id, expectedHeadVersion: prose.version, content: prose.content })
  }
  return setting.id
}

async function realHeads(workId: string): Promise<Record<string, [number, string]>> {
  const list = await artifacts(workId)
  const heads: Record<string, [number, string]> = {}
  for (const a of list) {
    if (a.chapter === undefined || a.chapter === 1) heads[a.kind] = [a.version, a.humanStatus]
  }
  return heads
}

async function executeReal(workId: string, command: Command, initialSettingId?: string): Promise<string> {
  const base = `/api/works/${workId}`
  const list = await artifacts(workId)
  const head = (kind: string) => headList(list, kind, kind === 'beat' || kind === 'prose' ? 1 : undefined)
  const [op, arg1, arg2, arg3, arg4] = command
  const realId = (requested: unknown, actual?: string) => (requested === '*' ? actual ?? 'missing' : String(requested))
  const ok = (res: { status: number; json: JsonBody }, success = 200) => (res.status === success ? 'ok' : String(res.json.code))

  if (op === 'finalize') {
    const kind = String(arg1)
    const target = head(kind)
    const expectedId = realId(arg2, target?.id)
    if (kind === 'outline') return ok(await http('POST', `${base}/artifacts/outline/approve`, { expectedArtifactId: expectedId, expectedHeadVersion: arg3 }))
    if (kind === 'setting') {
      const content = target?.content ?? { overview: '概要', world: [{ title: '世界', content: '规则' }], characters: [{ title: '主角', content: '成长' }], factions: [], relationships: [], extensions: [] }
      return ok(await http('POST', `${base}/artifacts/setting/approve`, { content, expectedHeadVersion: arg3 }))
    }
    if (kind === 'beat') {
      const content = target?.content ?? { title: '章纲', goal: '目标', writingPlan: [{ title: '安排', content: '内容' }], ending: '落点' }
      return ok(await http('POST', `${base}/artifacts/beat/approve`, { chapter: 1, expectedArtifactId: expectedId, expectedHeadVersion: arg3, content }))
    }
    return ok(await http('POST', `${base}/artifacts/prose/approve`, { chapter: 1, expectedArtifactId: expectedId, expectedHeadVersion: arg3, content: { text: arg4 ? '正文非空内容' : '  ' } }))
  }
  if (op === 'save_prose') {
    const target = head('prose')
    return ok(await http('POST', `${base}/artifacts/prose/save`, {
      chapter: 1, expectedArtifactId: realId(arg1, target?.id), expectedHeadVersion: arg2,
      expectedHumanStatus: arg3, content: { text: arg4 ? '编辑后的正文' : '' },
    }))
  }
  if (op === 'select_creative') {
    const target = head('creative')
    return ok(await http('POST', `${base}/artifacts/creative/select`, { directionId: target?.content.directions?.[0]?.directionId ?? 'missing', expectedHeadVersion: arg1 }))
  }
  if (op === 'save_creative_draft') {
    const target = head('creative')
    const content = target?.content ?? { directions: [{ directionId: 'missing', title: '方向', hook: '钩子', tags: [], synopsis: '概要', characters: [], setting: [], payoffs: [], outline: [] }] }
    return ok(await http('PUT', `${base}/artifacts/creative`, { content, expectedHeadVersion: arg1 }))
  }
  if (op === 'generic_set_status') {
    const kind = String(arg1)
    return ok(await http('POST', `${base}/approve`, { kind, ...(kind === 'beat' || kind === 'prose' ? { chapter: 1 } : {}) }))
  }
  if (op === 'propose_extension') {
    const setting = head('setting')
    const expectedBase = arg3 === '*'
      ? { artifactId: setting?.id ?? 'missing', version: setting?.version ?? 1 }
      : { artifactId: arg3 === 1 ? (initialSettingId ?? setting?.id ?? 'missing') : (setting?.id ?? 'missing'), version: arg3 }
    const res = await http('POST', `${base}/setting-extensions`, {
      requestId: REQ_UUID,
      expectedBase,
      extension: { title: '补充设定', items: [{ title: '旧桥规则', content: String(arg2) }] },
    })
    return res.status === 201 || res.status === 200 ? 'ok' : String(res.json.code)
  }
  if (op === 'approve_extension' || op === 'cancel_extension') {
    const resourceRes = await fetch(`${server.url}${base}/setting-extensions/${REQ_UUID}`)
    if (resourceRes.status === 404) return 'setting-extension-not-found'
    const resource = await resourceRes.json() as { base?: { artifactId: string; version: number } | null }
    const expectedBase = resource.base ?? { artifactId: 'missing', version: 1 }
    const action = op === 'approve_extension' ? 'approve' : 'cancel'
    return ok(await http('POST', `${base}/setting-extensions/${REQ_UUID}/${action}`, { requestId: REQ_UUID, expectedBase }))
  }
  if (op === 'regenerate_pending_beat') {
    const beat = head('beat')
    const content = beat?.content ?? { title: '', goal: '', writingPlan: [], ending: '' }
    return ok(await http('POST', `${base}/artifacts/beat/regenerate`, {
      chapter: 1, expectedArtifactId: beat?.id ?? 'missing', expectedHeadVersion: arg1, content, instructions: '调整节奏',
    }))
  }
  if (op === 'regenerate_chapter_beat') {
    const beat = head('beat')
    const prose = head('prose')
    const binding = {
      mode: 'chapter-regeneration',
      expectedBeat: { artifactId: beat?.id ?? 'missing', version: arg1 },
      expectedProse: { artifactId: prose?.id ?? 'missing', version: arg2 },
    }
    return ok(await http('POST', `${base}/artifacts/beat/regenerate`, {
      chapter: 1, expectedArtifactId: beat?.id ?? 'missing', expectedHeadVersion: arg1,
      content: beat?.content ?? { title: '', goal: '', writingPlan: [], ending: '' }, instructions: '重排本章', regeneration: binding,
    }))
  }
  if (op === 'select_beat_variant') {
    const current = head('beat')
    const histRes = await fetch(`${server.url}${base}/artifacts/beat/1/versions/${arg3}?artifactId=${encodeURIComponent(current?.id ?? 'missing')}`)
    const original = histRes.status === 404 ? undefined : await histRes.json() as Artifact
    if (!original) {
      const fallbackContent = { title: '原章纲', goal: '目标', writingPlan: [{ itemId: 'b1', title: '安排', content: '内容' }], ending: '落点' }
      const res = await http('POST', `${base}/artifacts/beat/select`, {
        chapter: 1, expectedArtifactId: current?.id ?? 'missing', expectedHeadVersion: arg2,
        originalArtifactId: 'missing', originalVersion: arg3, originalContent: fallbackContent, choice: arg1,
      })
      return ok(res)
    }
    return ok(await http('POST', `${base}/artifacts/beat/select`, {
      chapter: 1, expectedArtifactId: current?.id ?? 'missing', expectedHeadVersion: arg2,
      originalArtifactId: original.id, originalVersion: original.version, originalContent: original.content, choice: arg1,
    }))
  }
  if (op === 'start_next_chapter') {
    const res = await http('POST', `${base}/chapters/start`, { chapter: 2, expectedPreviousProseId: arg1, expectedPreviousProseVersion: arg2 })
    return ok(res)
  }
  throw new Error(`unhandled command ${JSON.stringify(command)}`)
}

const idArb = fc.constantFrom('*', '*', '*', 'wrong-id')
const commandArb: fc.Arbitrary<Command> = fc.oneof(
  fc.tuple(fc.constant('finalize'), fc.constantFrom('outline', 'setting', 'beat', 'prose'), idArb, fc.integer({ min: 1, max: 3 }), fc.boolean()),
  fc.tuple(fc.constant('save_prose'), idArb, fc.integer({ min: 1, max: 3 }), fc.constantFrom('pending', 'approved'), fc.boolean()),
  fc.tuple(fc.constant('select_creative'), fc.integer({ min: 1, max: 3 })),
  fc.tuple(fc.constant('save_creative_draft'), fc.integer({ min: 1, max: 3 })),
  fc.tuple(fc.constant('generic_set_status'), fc.constantFrom('setting', 'beat', 'prose', 'creative'), fc.constant('approved')),
  fc.tuple(fc.constant('propose_extension'), fc.constant('req-1'), fc.constantFrom('新设定：雨夜旧桥', '冲突设定文本'), fc.constantFrom('*', 1, 2, 3)),
  fc.tuple(fc.constant('approve_extension'), fc.constant('req-1')),
  fc.tuple(fc.constant('cancel_extension'), fc.constant('req-1')),
  fc.tuple(fc.constant('regenerate_pending_beat'), fc.integer({ min: 1, max: 3 })),
  fc.tuple(fc.constant('regenerate_chapter_beat'), fc.integer({ min: 1, max: 3 }), fc.integer({ min: 1, max: 3 })),
  fc.tuple(fc.constant('select_beat_variant'), fc.constantFrom('new', 'original'), fc.integer({ min: 1, max: 3 }), fc.integer({ min: 1, max: 2 })),
  fc.tuple(fc.constant('start_next_chapter'), fc.constantFrom('*', 'wrong-id'), fc.integer({ min: 1, max: 3 })),
)

describe('differential property: verified ReferenceModel vs real Python FastAPI/SQLite server', () => {
  it('replays an approved extension against its original v1 artifactId after head advances (CI seed 483946816)', async () => {
    const commands: Command[] = [
      ['approve_extension', 'req-1'],
      ['propose_extension', 'req-1', '新设定：雨夜旧桥', 1],
      ['save_prose', '*', 1, 'pending', false],
    ]
    const expectedSteps = await askOracle('extension-proposed', commands)
    const work = (await http('POST', '/api/works', { seed: 'ci-replay-repro' })).json as { id: string }
    const initialSettingId = await seedFrontier(work.id, 'extension-proposed')
    for (let i = 0; i < commands.length; i += 1) {
      const actual = await executeReal(work.id, commands[i]!, initialSettingId)
      expect({ i, cmd: commands[i], outcome: actual }).toEqual({ i, cmd: commands[i], outcome: expectedSteps[i]!.outcome })
    }
  }, 30_000)

  it('matches outcome codes and head versions/statuses across arbitrary command sequences', async () => {
    await fc.assert(fc.asyncProperty(
      fc.constantFrom<Frontier>('initial', 'prose-pending', 'extension-proposed', 'chapter1-approved'),
      fc.array(commandArb, { minLength: 1, maxLength: 10 }),
      async (frontier, commands) => {
        const work = (await http('POST', '/api/works', { seed: `差分-${frontier}` })).json as { id: string }
        const initialSettingId = await seedFrontier(work.id, frontier)
        const first = await realHeads(work.id)
        const normalized = commands.map(cmd => cmd[0] === 'start_next_chapter' && cmd[1] === '*'
          ? ['start_next_chapter', 'missing', cmd[2]] as Command
          : cmd)
        const expectedSteps = await askOracle(frontier, normalized)
        for (let i = 0; i < normalized.length; i += 1) {
          const actual = await executeReal(work.id, normalized[i]!, initialSettingId)
          expect({ i, cmd: normalized[i], outcome: actual }).toEqual({ i, cmd: normalized[i], outcome: expectedSteps[i]!.outcome })
          expect({ i, heads: await realHeads(work.id) }).toEqual({ i, heads: expectedSteps[i]!.heads })
        }
        void first
      },
    ), { numRuns: 40 })
  }, 90_000)
})
