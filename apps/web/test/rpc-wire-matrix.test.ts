import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  advance, approveArtifact, approveOutline, createWork, getAgentFile, getAuthorConfig, getBadExample, getConfig, getWork,
  listBadExamples, listWorks, markBadExample, regenerateCreative, saveAuthorConfig, saveCreativeDraft, saveOutlineDraft,
  selectCreativeDirection, startChapter, uploadAgentFile,
} from '../src/api.js'
import { postBeatCommand, postBeatVariantSelection } from '../src/beat-api.js'
import { postProseCommand } from '../src/prose-api.js'
import { postSettingApproval } from '../src/setting-api.js'

const workId = 'work/含空格?'
const requestId = '00000000-0000-4000-8000-000000000001'
const creative = { directions: [{ directionId: 'direction-1', title: '方向', hook: '钩子', tags: [], synopsis: '梗概', characters: [], setting: [], payoffs: [], outline: [] }] }
const outline = { arcs: [1, 2, 3].map(i => ({ title: `弧线${i}`, conflict: '冲突', development: '发展', resolution: '解决', segments: [{ title: '点一', summary: '概要', outcome: '结果' }, { title: '点二', summary: '概要', outcome: '结果' }] })) }
const setting = { overview: '概览', world: [{ itemId: 'world-1', title: '世界', content: '内容' }], characters: [{ itemId: 'character-1', title: '人物', content: '内容' }], factions: [], relationships: [], extensions: [] }
const beatRequest = { chapter: 1, expectedArtifactId: 'beat-1', expectedHeadVersion: 1, content: { title: '', goal: '', writingPlan: [], ending: '' }, instructions: '' }
const proseRequest = { chapter: 1, expectedArtifactId: 'prose-1', expectedHeadVersion: 1, content: { text: '' }, instructions: '' }
const authorDocument = { preferences: {}, defaults: {}, steps: {} }
const base = { artifactId: 'setting-1', version: 1 }

type Call = { url: string; init: RequestInit | undefined }

const json = (value: object) => JSON.stringify(value)

afterEach(() => vi.unstubAllGlobals())

describe('per-operation typed Web wire matrix', () => {
  it('sends one exact encoded request for every migrated wrapper operation', async () => {
    const calls: Call[] = []
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), init })
      return new Response('{}', { status: 200 })
    }))
    const badExample = { requestId, chapter: 1, sourceArtifactId: 'prose-1', sourceVersion: 1, sourceHash: 'a'.repeat(64), start: 0, end: 4, text: 'text', note: '' }
    const authorSave = { requestId, expectedRevision: 0, document: authorDocument }
    const agentFile = { requestId, kind: 'skill' as const, text: 'skill' }
    const creativeRegenerate = { expectedArtifactId: null, expectedHeadVersion: null, instructions: '' }
    const outlineApprove = { expectedArtifactId: 'outline-1', expectedHeadVersion: 1 }
    const chapterStart = { chapter: 2, expectedPreviousProseId: 'prose-1', expectedPreviousProseVersion: 1 }
    const beatSelect = { ...beatRequest, originalArtifactId: 'beat-0', originalVersion: 1, originalContent: beatRequest.content, choice: 'new' as const }
    const proseSave = { ...proseRequest, expectedHumanStatus: 'pending' as const }
    const tasks: Array<() => Promise<unknown>> = [
      getConfig, listWorks, () => getWork(workId), () => createWork({ seed: 'seed' }),
      () => markBadExample(workId, badExample), () => getBadExample(workId, 'sample/1'), () => listBadExamples(workId, { chapter: 1, after: 2 }),
      () => getAuthorConfig(workId), () => saveAuthorConfig(workId, authorSave), () => uploadAgentFile(workId, agentFile), () => getAgentFile(workId, 'file/1'),
      () => saveCreativeDraft(workId, creative, 1), () => selectCreativeDirection(workId, 'direction/1', 1), () => regenerateCreative(workId, creativeRegenerate),
      () => saveOutlineDraft(workId, outline, 1), () => approveOutline(workId, outlineApprove), () => advance(workId), () => startChapter(workId, chapterStart),
      () => approveArtifact(workId, 'setting'), () => postBeatCommand(workId, { operation: 'approve-beat', request: beatRequest }),
      () => postBeatCommand(workId, { operation: 'regenerate-beat', request: beatRequest }), () => postBeatVariantSelection(workId, beatSelect),
      () => postProseCommand(workId, { operation: 'approve-prose', request: proseRequest }), () => postProseCommand(workId, { operation: 'regenerate-prose', request: proseRequest }),
      () => postProseCommand(workId, { operation: 'save-prose', request: proseSave }), () => postSettingApproval(workId, { content: setting, expectedHeadVersion: 1 }),
    ]
    const root = `/api/works/${encodeURIComponent(workId)}`
    const expected = [
      ['GET', '/api/config'], ['GET', '/api/works'], ['GET', root], ['POST', '/api/works', json({ seed: 'seed' })],
      ['POST', `${root}/bad-examples`, json(badExample)], ['GET', `${root}/bad-examples/sample%2F1`], ['GET', `${root}/bad-examples?chapter=1&after=2`],
      ['GET', `${root}/agent-config`], ['PUT', `${root}/agent-config`, json(authorSave)], ['POST', `${root}/agent-files`, json(agentFile)], ['GET', `${root}/agent-files/file%2F1`],
      ['PUT', `${root}/artifacts/creative`, json({ content: creative, expectedHeadVersion: 1 })], ['POST', `${root}/artifacts/creative/select`, json({ directionId: 'direction/1', expectedHeadVersion: 1 })],
      ['POST', `${root}/artifacts/creative/regenerate`, json(creativeRegenerate)], ['PUT', `${root}/artifacts/outline`, json({ content: outline, expectedHeadVersion: 1 })],
      ['POST', `${root}/artifacts/outline/approve`, json(outlineApprove)], ['POST', `${root}/advance`], ['POST', `${root}/chapters/start`, json(chapterStart)],
      ['POST', `${root}/approve`, json({ kind: 'setting' })], ['POST', `${root}/artifacts/beat/approve`, json(beatRequest)], ['POST', `${root}/artifacts/beat/regenerate`, json(beatRequest)],
      ['POST', `${root}/artifacts/beat/select`, json(beatSelect)], ['POST', `${root}/artifacts/prose/approve`, json(proseRequest)], ['POST', `${root}/artifacts/prose/regenerate`, json(proseRequest)],
      ['POST', `${root}/artifacts/prose/save`, json(proseSave)], ['POST', `${root}/artifacts/setting/approve`, json({ content: setting, expectedHeadVersion: 1 })],
    ] as const
    for (const task of tasks) await task().catch(() => undefined)
    expect(calls).toHaveLength(tasks.length)
    const deadlineFree = new Set([0, 1, 3, 18])
    for (const [index, [call, [method, url, body]]] of calls.map((call, index) => [index, [call, expected[index]] as const] as const)) {
      expect(call.init?.method ?? 'GET').toBe(method)
      expect(call.url).toBe(url)
      expect(call.init?.body).toBe(body)
      const contentType = new Headers(call.init?.headers).get('content-type')
      expect(contentType).toBe(body === undefined ? null : 'application/json')
      expect(call.init?.signal instanceof AbortSignal).toBe(!deadlineFree.has(index))
    }
  })

  it('preserves abort propagation and unknown-write classification without replay', async () => {
    const fetcher = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      expect(init?.signal).toBeInstanceOf(AbortSignal)
      return new Response('{}', { status: 503 })
    })
    vi.stubGlobal('fetch', fetcher)
    await startChapter(workId, { chapter: 2, expectedPreviousProseId: 'prose-1', expectedPreviousProseVersion: 1 }).catch(error => {
      expect(error).toMatchObject({ writeOutcome: 'unknown' })
    })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })
})
