import { Hono } from 'hono'
import { contractJson, responseUnavailable } from '../contract-response.js'
import { bodyLimit } from 'hono/body-limit'
import type { Context } from 'hono'
import { z } from 'zod'
import {
  creativeContentSchema,
  creativeLimits, creativeRegenerateRequestSchema,
  outlineContentSchema,
  settingApproveRequestSchema,
  settingLimits,
  beatApproveRequestSchema, beatRequestHeadSchema, beatLimits, beatCommandResponseSchema, beatCommandErrorSchema,
  beatRegenerateRequestSchema, beatVariantSelectionRequestSchema, beatVariantSelectionResponseSchema,
  proseApproveRequestSchema, proseRequestHeadSchema, proseLimits, proseCommandResponseSchema, proseCommandErrorSchema,
  proseRegenerateRequestSchema, proseSaveRequestSchema,
  diagnosticQuerySchema,
  workViewSchema, startChapterRequestSchema,
  workCreateRequestSchema, workListResponseSchema, workSchema, artifactSchema,
  creativeDraftRequestSchema, selectCreativeRequestSchema, outlineDraftRequestSchema, approveRequestSchema,
  outlineApprovalRequestSchema, outlineApprovalResponseSchema, outlineApprovalRequestBytes,
  advanceOutcomeDtoSchema, pipelineStateSchema, settingApproveResponseSchema, diagnosticResponseSchema, httpErrorSchema,
} from '@agent4novel/contracts'
import type { BeatApproveRequest, BeatRegenerateRequest, ProseApproveRequest, ProseRegenerateRequest, ProseSaveRequest, ApiError, Artifact, JsonValue, HumanStatus, ArtifactKind, OutlineContent, OutlineDraft, WorkflowState, WorkView, LlmTelemetry } from '@agent4novel/contracts'
import type { Pipeline } from '../pipeline/pipeline.js'
import { KnownError } from '../errors.js'
import { diagnosticsFor, withRequest, currentRequest, recordCommand } from '../steps/telemetry.js'
import type { WorkStore } from '../store/work-store.js'
import { approveSetting, SettingValidationError } from '../setting-review.js'
import { approveBeat } from '../beat-review.js'
import { observeBeat, BeatCommandError, beatFailureCode } from '../beat-command.js'
import { approveProse, saveProse } from '../prose-review.js'
import { observeProse, ProseCommandError, proseFailureCode, proseResponseError } from '../prose-command.js'
import { safeLog } from '../safe-log.js'
import { chapterSummaries, chapterWorkflow, currentChapterOf } from '../chapter-view.js'
import { typedJson, typedQuery } from '../rpc-input.js'

// id 规整(#4 决策 6):已有 id 保留(上下移/编辑不动标识),新项(无 id)按「现存最大序号 +1」
// 补注入,保持与生成时相同的位置编号格式(删除后按位置重排会撞号,故取 max+1)
function nextId(prefix: string, existing: string[]): string {
  const max = existing.reduce((m, id) => {
    const match = /(\d+)$/.exec(id)
    return match ? Math.max(m, Number(match[1])) : m
  }, 0)
  return `${prefix}${max + 1}`
}

function normalizeOutlineIds(workId: string, draft: OutlineDraft): OutlineContent {
  const content = {
    arcs: draft.arcs.map((arc) => {
      const arcId = arc.arcId ?? nextId(`${workId}-arc-`, draft.arcs.map((a) => a.arcId ?? ''))
      return {
        ...arc,
        arcId,
        segments: arc.segments.map((seg) => ({
          ...seg,
          segmentId: seg.segmentId ?? nextId(`${arcId}-seg-`, arc.segments.map((x) => x.segmentId ?? '')),
        })),
      }
    }),
  }
  return outlineContentSchema.parse(content)
}

function errorBody(code: string, message: string, retryable = false, attemptId?: string): ApiError {
  return { code, message, retryable, ...(attemptId ? { attemptId } : {}) }
}

async function readJsonBody(c: Context) {
  try {
    return { ok: true as const, data: await c.req.json() }
  } catch {
    return { ok: false as const, response: c.json(errorBody('bad-json', 'invalid json body'), 400) }
  }
}

// 错误分类(#3c 决策 16):依赖未就绪/版本冲突 409,内容非法 400/422,
// 模型输出非法 502,不可用/超时 503/504,未知 500
function routeError(c: Context, err: unknown) {
  const msg = err instanceof Error ? err.message : String(err)
  if (err instanceof KnownError) {
    const body = errorBody(err.code, msg, err.retryable, err.attemptId)
    switch (err.code) {
      case 'invalid-input':
        return c.json(body, 400)
      case 'work-not-found':
      case 'artifact-not-found':
        return c.json(body, 404)
      case 'chapter-not-ready':
      case 'advance-in-progress':
      case 'version-conflict':
      case 'upstream-changed':
      case 'artifact-already-approved':
      case 'setting-gate-not-ready':
      case 'setting-approval-required':
      case 'beat-approval-required':
      case 'beat-gate-not-ready':
      case 'prose-approval-required':
      case 'prose-gate-not-ready':
      case 'direction-not-selected':
        return c.json(body, 409)
      case 'llm-invalid-output':
        return c.json(body, 502)
      case 'llm-timeout':
        return c.json(body, 504)
      case 'llm-unavailable':
        return c.json(body, 503)
      case 'input-budget-exceeded':
        return c.json(body, 422)
    }
  }
  return responseUnavailable(c)
}

// The same observed head validates the request and conditions the actual store commit.
function assertHead(c: Context, head: Artifact | undefined, expected: number) {
  if (!head || head.version !== expected) {
    return c.json(errorBody('version-conflict', 'artifact head changed'), 409)
  }
  return null
}

function appendFromHead(c: Context, store: WorkStore, head: Artifact, content: JsonValue, humanStatus: HumanStatus = 'pending') {
  try {
    const artifact = store.appendArtifact(head.workId, head.kind, content, { chapter: head.chapter, humanStatus,
      preconditions: [{ kind: head.kind, chapter: head.chapter,
        head: { artifactId: head.id, version: head.version, humanStatus: head.humanStatus } }],
    })
    return contractJson(c, artifactSchema, artifact)
  } catch (error) { return routeError(c, error) }
}

// 读模型(#3c 决策 11,#4 按 pendingGate.kind 分派):与 artifacts 同一快照派生,web 只渲染不重建状态机
function workflowOf(
  state: ReturnType<Pipeline['getState']>,
  failure: { stepId: string; code: string; retryable: boolean } | null,
  completionKind: ArtifactKind | undefined,
): {
  workflowState: WorkflowState
  allowedActions: string[]
} {
  switch (state.stage) {
    case 'ready':
      // 最近一次 advance 失败过 → failed(可重试,重试 = 同一 advance)
      if (failure) return { workflowState: 'failed', allowedActions: failure.retryable ? ['generate'] : [] }
      return { workflowState: 'ready-to-generate', allowedActions: ['generate'] }
    case 'awaiting-approval': {
      // 按关卡 kind 显式分派(新节点进来必须在此登记,否则响亮失败)
      const gate = state.pendingGate?.kind
      if (gate === 'creative') {
        return { workflowState: 'awaiting-selection', allowedActions: ['save-draft', 'select', 'generate'] }
      }
      if (gate === 'outline') {
        return { workflowState: 'awaiting-outline-review', allowedActions: ['save-draft', 'approve'] }
      }
      if (gate === 'setting') {
        return { workflowState: 'awaiting-setting-review', allowedActions: ['approve'] }
      }
      if (gate === 'beat') {
        return { workflowState: 'awaiting-beat-review', allowedActions: ['approve', 'regenerate'] }
      }
      if (gate === 'prose') {
        return { workflowState: 'awaiting-prose-review', allowedActions: ['save-draft', 'approve', 'regenerate'] }
      }
      throw new Error(`unknown gate kind: ${gate ?? 'none'}`)
    }
    case 'complete':
      return { workflowState: completionKind === 'prose' ? 'prose-approved' : completionKind === 'beat' ? 'beat-approved' : completionKind === 'setting' ? 'setting-approved' : 'outline-approved', allowedActions: completionKind === 'prose' ? ['save-draft'] : [] }
    case 'blocked':
      return { workflowState: 'ready-to-generate', allowedActions: [] }
  }
}

export type WorksRoutesDeps = {
  store: WorkStore
  pipeline: Pipeline
  meta?: { demo: boolean }
}

export function worksRoutes({ store, pipeline, meta }: WorksRoutesDeps) {
  const app = new Hono()
  app.onError((_error, c) => responseUnavailable(c))
  app.use('*', async (c, next) => {
    await next()
    if (c.res.status >= 400) {
      const body: unknown = await c.res.clone().json().catch(() => null)
      if (!httpErrorSchema.safeParse(body).success) c.res = responseUnavailable(c)
    }
  })

  // Historical chapter artifacts are an explicit Harness read surface. The
  // current work view intentionally exposes only heads; this route requires
  // both the immutable identity and version so a caller cannot accidentally
  // treat a newer head as the requested history.
  app.use('/api/works/:id/artifacts/:kind/:chapter/versions/:version', typedQuery(z.object({ artifactId: z.string().min(1).max(128) }).strict()))
  const routes1 = app.get('/api/works/:id/artifacts/:kind/:chapter/versions/:version', c => {
    const parsed = z.object({
      kind: z.enum(['beat', 'prose']), chapter: z.coerce.number().int().positive().safe(),
      version: z.coerce.number().int().positive().safe(), artifactId: z.string().min(1).max(128),
    }).strict().safeParse({
      kind: c.req.param('kind'), chapter: c.req.param('chapter'), version: c.req.param('version'), artifactId: c.req.query('artifactId'),
    })
    if (!parsed.success) return c.json(errorBody('invalid-input', 'invalid historical artifact reference'), 400)
    if (!store.getWork(c.req.param('id'))) return c.json(errorBody('work-not-found', 'work not found'), 404)
    const artifact = store.getArtifactVersion(c.req.param('id'), parsed.data.kind, parsed.data.chapter, parsed.data.artifactId, parsed.data.version)
    if (!artifact) return c.json(errorBody('artifact-not-found', 'artifact version not found'), 404)
    return contractJson(c, artifactSchema, artifact)
  })

  app.use('/api/works/:id/artifacts/beat/*', async (_c, next) => withRequest(crypto.randomUUID(), meta?.demo ?? true, next))
  const rejectBeatRequest = (c: Context, code: 'bad-json' | 'invalid-input' | 'unsupported-chapter' | 'payload-too-large') => {
    const scope = currentRequest()!
    const failure = beatCommandErrorSchema.parse({
      code, message: code, retryable: false,
      command: { kind: 'request-rejected', requestId: scope.requestId, operation: c.req.path.endsWith('/regenerate') ? 'regenerate-beat' : 'approve-beat',
        executionMode: scope.executionMode, latencyMs: Date.now() - scope.startedAt, writeOutcome: 'not-committed', failureStage: 'request', attemptIds: [] },
    })
    const workId = c.req.param('id')
    if (workId) recordCommand(workId, failure.command, code)
    return c.json(failure, code === 'payload-too-large' ? 413 : 400)
  }
  const beatHandler = <Operation extends 'approve' | 'regenerate'>(operation: Operation) => async (c: Context<{}, '/api/works/:id/artifacts/beat/:operation', { in: { json: Operation extends 'approve' ? BeatApproveRequest : BeatRegenerateRequest }; out: { json: Operation extends 'approve' ? BeatApproveRequest : BeatRegenerateRequest } }>) => {
    let body: unknown
    try { body = await c.req.json() } catch { return rejectBeatRequest(c, 'bad-json') }
    const head = beatRequestHeadSchema.passthrough().safeParse(body)
    if (!head.success) {
      const unsupported = head.error.issues.some(issue => issue.path[0] === 'chapter')
      return rejectBeatRequest(c, unsupported ? 'unsupported-chapter' : 'invalid-input')
    }
    const parsed = (operation === 'approve' ? beatApproveRequestSchema : beatRegenerateRequestSchema).safeParse(body)
    if (!parsed.success && parsed.error.issues.some(issue => issue.path[0] !== 'content' && issue.path[0] !== 'instructions')) return rejectBeatRequest(c, 'invalid-input')
    const workId = c.req.param('id')
    try {
      if (!parsed.success) await observeBeat(workId, operation === 'approve' ? 'approve-beat' : 'regenerate-beat', { artifactId: head.data.expectedArtifactId, version: head.data.expectedHeadVersion }, execution => {
        execution.stage = 'input'
        throw parsed.error
      }, head.data.chapter)
      if (!parsed.success) throw new Error('unreachable')
      const result = operation === 'approve'
        ? await approveBeat(store, workId, beatApproveRequestSchema.parse(parsed.data))
        : await pipeline.regenerateBeat(workId, beatRegenerateRequestSchema.parse(parsed.data))
      const state = pipeline.getState(workId)
      const targetWorkflow = operation === 'regenerate' ? chapterWorkflow(store.getWork(workId)!, head.data.chapter, pipeline.repeatChapters) : null
      return c.json(beatCommandResponseSchema.parse({ ...result,
        workflow: targetWorkflow ?? { ...workflowOf(state, pipeline.failureOf(workId), pipeline.completionKind), nextStepId: state.nextStepId },
        telemetry: currentRequest()!.telemetry,
      }))
    } catch (err) {
      if (!(err instanceof BeatCommandError)) return c.json(errorBody('internal-error', 'beat response unavailable'), 500)
      const known = err.cause instanceof KnownError ? err.cause : undefined
      const invalid = err.cause instanceof z.ZodError ? err.cause : undefined
      const code = beatFailureCode(err.cause, err.command.failureStage ?? 'response')
      const status = code === 'invalid-content' || code === 'input-budget-exceeded' ? 422 : code === 'work-not-found' || code === 'artifact-not-found' ? 404
        : code === 'llm-invalid-output' ? 502 : code === 'llm-unavailable' ? 503 : code === 'llm-timeout' ? 504 : known ? 409 : 500
      return c.json(beatCommandErrorSchema.parse({
        code, message: code, retryable: known?.retryable ?? false, command: err.command, telemetry: currentRequest()!.telemetry,
        ...(known?.inputBudget ? { inputBudget: known.inputBudget } : {}),
        ...(invalid && code === 'invalid-content' ? { issues: invalid.issues.slice(0, 128).map(issue => ({ path: issue.path[0] === 'content' || issue.path[0] === 'instructions' ? issue.path : ['content', ...issue.path], code: issue.code, message: 'invalid field' })) } : {}),
      }), status)
    }
  }
  const routes2 = routes1
    .post('/api/works/:id/artifacts/beat/approve', bodyLimit({
    maxSize: beatLimits.bodyBytes, onError: c => rejectBeatRequest(c, 'payload-too-large'),
  }), typedJson(beatApproveRequestSchema), beatHandler('approve'))
    .post('/api/works/:id/artifacts/beat/regenerate', bodyLimit({
    maxSize: beatLimits.bodyBytes, onError: c => rejectBeatRequest(c, 'payload-too-large'),
  }), typedJson(beatRegenerateRequestSchema), beatHandler('regenerate'))

  const routes3 = routes2.post('/api/works/:id/artifacts/beat/select', bodyLimit({
    maxSize: beatLimits.bodyBytes,
    onError: c => c.json(errorBody('payload-too-large', 'request body too large'), 413),
  }), typedJson(beatVariantSelectionRequestSchema), async c => {
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = beatVariantSelectionRequestSchema.safeParse(body.data)
    if (!parsed.success) return c.json(errorBody('invalid-input', 'invalid beat variant selection'), 400)
    try {
      const result = await pipeline.selectBeatVariant(c.req.param('id'), parsed.data)
      return c.json(beatVariantSelectionResponseSchema.parse(result))
    } catch (error) {
      if (error instanceof KnownError) {
        const status = error.code === 'work-not-found' || error.code === 'artifact-not-found' ? 404 : 409
        return c.json(errorBody(error.code, error.message, error.retryable), status)
      }
      return c.json(errorBody('internal-error', 'beat variant selection unavailable'), 500)
    }
  })

  app.use('/api/works/:id/artifacts/prose/*', async (_c, next) => withRequest(crypto.randomUUID(), meta?.demo ?? true, next))
  const rejectProseRequest = (c: Context, code: 'bad-json' | 'invalid-input' | 'unsupported-chapter' | 'payload-too-large') => {
    const scope = currentRequest()!
    const failure = proseCommandErrorSchema.parse({
      code, message: code, retryable: false,
      command: { kind: 'request-rejected', requestId: scope.requestId, operation: c.req.path.endsWith('/save') ? 'save-prose' : c.req.path.endsWith('/regenerate') ? 'regenerate-prose' : 'approve-prose',
        executionMode: scope.executionMode, latencyMs: Date.now() - scope.startedAt, writeOutcome: 'not-committed', failureStage: 'request', attemptIds: [] },
    })
    const workId = c.req.param('id')
    if (workId) recordCommand(workId, failure.command, code)
    return c.json(failure, code === 'payload-too-large' ? 413 : 400)
  }
  const proseHandler = <Operation extends 'approve' | 'regenerate' | 'save'>(operation: Operation) => async (c: Context<{}, '/api/works/:id/artifacts/prose/:operation', { in: { json: Operation extends 'approve' ? ProseApproveRequest : Operation extends 'save' ? ProseSaveRequest : ProseRegenerateRequest }; out: { json: Operation extends 'approve' ? ProseApproveRequest : Operation extends 'save' ? ProseSaveRequest : ProseRegenerateRequest } }>) => {
    let body: unknown
    try { body = await c.req.json() } catch { return rejectProseRequest(c, 'bad-json') }
    const head = (operation === 'save' ? proseRequestHeadSchema.extend({ expectedHumanStatus: z.enum(['pending', 'approved']) }) : proseRequestHeadSchema).passthrough().safeParse(body)
    if (!head.success) {
      const unsupported = head.error.issues.some(issue => issue.path[0] === 'chapter')
      return rejectProseRequest(c, unsupported ? 'unsupported-chapter' : 'invalid-input')
    }
    const parsed = (operation === 'approve' ? proseApproveRequestSchema : operation === 'save' ? proseSaveRequestSchema : proseRegenerateRequestSchema).safeParse(body)
    if (!parsed.success && parsed.error.issues.some(issue => issue.path[0] !== 'content' && issue.path[0] !== 'instructions')) return rejectProseRequest(c, 'invalid-input')
    const workId = c.req.param('id')
    try {
      if (!parsed.success) await observeProse(workId, operation === 'approve' ? 'approve-prose' : operation === 'save' ? 'save-prose' : 'regenerate-prose', {
        artifactId: head.data.expectedArtifactId, version: head.data.expectedHeadVersion,
        ...(operation === 'save' ? { humanStatus: head.data.expectedHumanStatus as 'pending' | 'approved' } : {}),
      }, execution => {
        execution.stage = 'input'
        throw parsed.error
      }, head.data.chapter)
      if (!parsed.success) throw new Error('unreachable')
      const result = operation === 'approve'
        ? await approveProse(store, workId, proseApproveRequestSchema.parse(parsed.data))
        : operation === 'save' ? await saveProse(store, workId, proseSaveRequestSchema.parse(parsed.data))
          : await pipeline.regenerateProse(workId, proseRegenerateRequestSchema.parse(parsed.data))
      try {
        const state = pipeline.getState(workId)
        const targetWorkflow = operation === 'regenerate' ? chapterWorkflow(store.getWork(workId)!, head.data.chapter, pipeline.repeatChapters) : null
        return c.json(proseCommandResponseSchema.parse({ ...result,
          workflow: targetWorkflow ?? { ...workflowOf(state, pipeline.failureOf(workId), pipeline.completionKind), nextStepId: state.nextStepId },
          telemetry: currentRequest()!.telemetry,
        }))
      } catch (cause) {
        throw proseResponseError(workId, result.command, cause)
      }
    } catch (err) {
      if (!(err instanceof ProseCommandError)) return c.json(errorBody('internal-error', 'prose response unavailable'), 500)
      const known = err.command.failureStage !== 'response' && err.cause instanceof KnownError ? err.cause : undefined
      const invalid = err.command.failureStage !== 'response' && err.cause instanceof z.ZodError ? err.cause : undefined
      const code = proseFailureCode(err.cause, err.command.failureStage ?? 'response')
      const status = code === 'invalid-content' || code === 'input-budget-exceeded' ? 422 : code === 'work-not-found' || code === 'artifact-not-found' ? 404
        : code === 'llm-invalid-output' ? 502 : code === 'llm-unavailable' ? 503 : code === 'llm-timeout' ? 504 : known ? 409 : 500
      return c.json(proseCommandErrorSchema.parse({
        code, message: code, retryable: known?.retryable ?? false, command: err.command, telemetry: currentRequest()!.telemetry,
        ...(known?.inputBudget ? { inputBudget: known.inputBudget } : {}),
        ...(invalid && code === 'invalid-content' ? { issues: invalid.issues.slice(0, 128).map(issue => ({ path: issue.path[0] === 'content' || issue.path[0] === 'instructions' ? issue.path : ['content', ...issue.path], code: issue.code, message: 'invalid field' })) } : {}),
      }), status)
    }
  }
  const routes4 = routes3
    .post('/api/works/:id/artifacts/prose/approve', bodyLimit({
    maxSize: proseLimits.bodyBytes, onError: c => rejectProseRequest(c, 'payload-too-large'),
  }), typedJson(proseApproveRequestSchema), proseHandler('approve'))
    .post('/api/works/:id/artifacts/prose/regenerate', bodyLimit({
    maxSize: proseLimits.bodyBytes, onError: c => rejectProseRequest(c, 'payload-too-large'),
  }), typedJson(proseRegenerateRequestSchema), proseHandler('regenerate'))
    .post('/api/works/:id/artifacts/prose/save', bodyLimit({
    maxSize: proseLimits.bodyBytes, onError: c => rejectProseRequest(c, 'payload-too-large'),
  }), typedJson(proseSaveRequestSchema), proseHandler('save'))

  const routes5 = routes4.post('/api/works/:id/artifacts/outline/approve', bodyLimit({
    maxSize: outlineApprovalRequestBytes,
    onError: c => c.json(errorBody('payload-too-large', 'outline approval request exceeds body limit'), 413),
  }), typedJson(outlineApprovalRequestSchema), async c => {
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = outlineApprovalRequestSchema.safeParse(body.data)
    if (!parsed.success) return c.json({ ...errorBody('invalid-input', 'invalid outline approval request'),
      issues: parsed.error.issues.map(({ path, code }) => ({ path, code, message: 'invalid field' })),
    }, 400)
    try {
      return contractJson(c, outlineApprovalResponseSchema, pipeline.approveOutline(c.req.param('id'), parsed.data))
    } catch (error) { return routeError(c, error) }
  })

  // creative 再生固定作者看到的 creative/caption 基线；成功只返回新 pending head。
  app.use('/api/works/:id/artifacts/creative/regenerate', async (_c, next) => withRequest(crypto.randomUUID(), meta?.demo ?? true, next))
  const routes6 = routes5.post('/api/works/:id/artifacts/creative/regenerate', bodyLimit({
    maxSize: creativeLimits.bodyBytes,
    onError: c => c.json(errorBody('payload-too-large', 'creative regeneration request exceeds body limit'), 413),
  }), typedJson(creativeRegenerateRequestSchema), async c => {
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = creativeRegenerateRequestSchema.safeParse(body.data)
    if (!parsed.success) {
      return c.json({ ...errorBody('invalid-input', 'invalid creative regeneration request'),
        issues: parsed.error.issues.map(({ path, code }) => ({ path, code, message: 'invalid field' })),
      }, 400)
    }
    const workId = c.req.param('id')
    try {
      const artifact = await pipeline.regenerateCreative(workId, parsed.data)
      safeLog({ event: 'pipeline.creative-regenerate', requestId: currentRequest()!.requestId, workId,
        outcome: 'committed', version: artifact.version })
      return contractJson(c, artifactSchema, artifact)
    } catch (err) {
      safeLog({ event: 'pipeline.creative-regenerate', requestId: currentRequest()!.requestId, workId,
        outcome: 'failed' })
      if (err instanceof z.ZodError) return c.json(errorBody('llm-invalid-output', 'creative output unavailable', true), 502)
      return routeError(c, err)
    }
  })

  const routes7 = routes6.post('/api/works/:id/artifacts/setting/approve', bodyLimit({
    maxSize: settingLimits.bodyBytes,
    onError: (c) => c.json(errorBody('payload-too-large', 'setting request exceeds body limit'), 413),
  }), typedJson(settingApproveRequestSchema), async (c) => {
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = settingApproveRequestSchema.safeParse(body.data)
    if (!parsed.success) {
      const contentError = parsed.error.issues.every((issue) => issue.path[0] === 'content')
      return c.json({
        ...errorBody(contentError ? 'invalid-content' : 'invalid-input', 'invalid setting request'),
        issues: parsed.error.issues.map(({ path, code, message }) => ({ path, code, message })),
      }, contentError ? 422 : 400)
    }
    try {
      return contractJson(c, settingApproveResponseSchema, approveSetting(store, c.req.param('id'), parsed.data))
    } catch (err) {
      if (err instanceof SettingValidationError) return c.json({
        ...errorBody('invalid-content', 'invalid setting content'),
        issues: err.issues.map(({ path, code, message }) => ({ path: ['content', ...path], code, message })),
      }, 422)
      return routeError(c, err instanceof KnownError ? err : new Error('setting approval failed'))
    }
  })

  const routes8 = routes7.get('/api/works', (c) => contractJson(c, workListResponseSchema, store.listWorks()))

  const routes9 = routes8.post('/api/works', typedJson(workCreateRequestSchema), async (c) => {
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = workCreateRequestSchema.safeParse(body.data)
    if (!parsed.success) {
      return c.json(
        { ...errorBody('invalid-input', 'invalid input'), issues: parsed.error.issues.map(({ path, code }) => ({ path, code, message: 'invalid field' })) },
        400,
      )
    }
    const work = store.createWork(parsed.data)
    return contractJson(c, workSchema, work, 201)
  })

  const routes10 = routes9.get('/api/works/:id', (c) => {
    const workId = c.req.param('id')
    const work = store.getWork(workId)
    if (!work) return c.json(errorBody('work-not-found', 'not found'), 404)
    const state = pipeline.getState(workId)
    const view: WorkView = {
      ...work,
      currentChapter: currentChapterOf(work), chapters: chapterSummaries(work, pipeline.repeatChapters),
      ...workflowOf(state, pipeline.failureOf(workId), pipeline.completionKind),
      nextStepId: state.nextStepId,
    }
    const parsed = workViewSchema.safeParse(view)
    if (!parsed.success) return c.json(errorBody('internal-error', 'invalid work snapshot'), 500)
    return c.json(parsed.data)
  })

  // saveCreativeDraft:存全部方向,永远 pending(不再是「人工保存即通过」)
  const routes11 = routes10.put('/api/works/:id/artifacts/creative', typedJson(creativeDraftRequestSchema), async (c) => {
    const workId = c.req.param('id')
    const work = store.getWork(workId)
    if (!work) return c.json(errorBody('work-not-found', 'not found'), 404)
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = creativeDraftRequestSchema.safeParse(body.data)
    if (!parsed.success) {
      return c.json(
        { ...errorBody('invalid-content', 'invalid content'), issues: parsed.error.issues.map(({ path, code }) => ({ path, code, message: 'invalid field' })) },
        422,
      )
    }
    const current = work.artifacts.find(a => a.kind === 'creative')
    const conflict = assertHead(c, current, parsed.data.expectedHeadVersion)
    if (conflict) return conflict
    return appendFromHead(c, store, current!, parsed.data.content)
  })

  // selectCreativeDirection:显式选定单方向 → 单方向新版本 + approved
  const routes12 = routes11.post('/api/works/:id/artifacts/creative/select', typedJson(selectCreativeRequestSchema), async (c) => {
    const workId = c.req.param('id')
    const work = store.getWork(workId)
    if (!work) return c.json(errorBody('work-not-found', 'not found'), 404)
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = selectCreativeRequestSchema.safeParse(body.data)
    if (!parsed.success) {
      return c.json(
        { ...errorBody('invalid-input', 'invalid input'), issues: parsed.error.issues.map(({ path, code }) => ({ path, code, message: 'invalid field' })) },
        400,
      )
    }
    const current = work.artifacts.find((a) => a.kind === 'creative')
    const conflict = assertHead(c, current, parsed.data.expectedHeadVersion)
    if (conflict) return conflict
    const content = creativeContentSchema.safeParse(current?.content)
    if (!current || !content.success) {
      return c.json(errorBody('artifact-not-found', 'no creative artifact'), 404)
    }
    const pack = content.data.directions.find((d) => d.directionId === parsed.data.directionId)
    if (!pack) {
      return c.json(
        errorBody('direction-not-selected', `direction not found: ${parsed.data.directionId}`),
        409,
      )
    }
    return appendFromHead(c, store, current, { directions: [pack] }, 'approved')
  })

  // saveOutlineDraft(#4):保存大纲草稿,永远 pending;新版通过走专用可见版本条件命令。
  const routes13 = routes12.put('/api/works/:id/artifacts/outline', typedJson(outlineDraftRequestSchema), async (c) => {
    const workId = c.req.param('id')
    const work = store.getWork(workId)
    if (!work) return c.json(errorBody('work-not-found', 'not found'), 404)
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = outlineDraftRequestSchema.safeParse(body.data)
    if (!parsed.success) {
      return c.json(
        { ...errorBody('invalid-content', 'invalid content'), issues: parsed.error.issues.map(({ path, code }) => ({ path, code, message: 'invalid field' })) },
        422,
      )
    }
    const current = work.artifacts.find(a => a.kind === 'outline')
    const conflict = assertHead(c, current, parsed.data.expectedHeadVersion)
    if (conflict) return conflict
    return appendFromHead(c, store, current!, normalizeOutlineIds(workId, parsed.data.content))
  })

  // advance = 推进到下一个关卡(链式);返回可穷举 outcome。
  // #14:响应内联本次推进期间的 LLM 遥测(账本 cursor 前后差集),Agent 一次调用拿到完整观测
  const routes14 = routes13.post('/api/works/:id/advance', async (c) => {
    const workId = c.req.param('id')
    const requestId = crypto.randomUUID()
    const started = Date.now()
    let telemetry: LlmTelemetry[] = []
    try {
      const outcome = await withRequest(requestId, meta?.demo ?? true, scope => {
        telemetry = scope.telemetry
        return pipeline.advance(workId)
      })
      safeLog({
          event: 'pipeline.advance',
          requestId,
          workId,
          outcome: outcome.kind,
          latencyMs: Date.now() - started,
        })
      return contractJson(c, advanceOutcomeDtoSchema, { ...outcome, telemetry })
    } catch (err) {
      if (err instanceof BeatCommandError) return c.json(beatCommandErrorSchema.parse({
        code: 'internal-error', message: 'internal-error', retryable: false, command: err.command, telemetry,
      }), 500)
      if (err instanceof ProseCommandError) return c.json(proseCommandErrorSchema.parse({
        code: 'internal-error', message: 'internal-error', retryable: false, command: err.command, telemetry,
      }), 500)
      if (err instanceof KnownError && err.code === 'advance-in-progress') {
        safeLog({ event: 'pipeline.lock-conflict', requestId, workId })
      }
      return routeError(c, err)
    }
  })

  const routes15 = routes14.post('/api/works/:id/chapters/start', bodyLimit({ maxSize: 4096, onError: c => c.json(errorBody('payload-too-large', 'chapter request exceeds body limit'), 413) }), typedJson(startChapterRequestSchema), async c => {
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = startChapterRequestSchema.safeParse(body.data)
    if (!parsed.success) return c.json(errorBody('invalid-input', 'invalid chapter start request'), 400)
    const requestId = crypto.randomUUID()
    let telemetry: LlmTelemetry[] = []
    try {
      const outcome = await withRequest(requestId, meta?.demo ?? true, scope => {
        telemetry = scope.telemetry
        return pipeline.startChapter(c.req.param('id'), parsed.data)
      })
      safeLog({ event: 'pipeline.start-chapter', requestId, workId: c.req.param('id'), chapter: parsed.data.chapter, outcome: outcome.kind })
      return contractJson(c, advanceOutcomeDtoSchema, { ...outcome, telemetry })
    } catch (err) {
      if (err instanceof BeatCommandError) return c.json(beatCommandErrorSchema.parse({
        code: 'internal-error', message: 'internal-error', retryable: false, command: err.command, telemetry,
      }), 500)
      return err instanceof KnownError ? routeError(c, err) : c.json(errorBody('internal-error', 'chapter response unavailable'), 500)
    }
  })

  // LLM 遥测查询口(#14):回看某作品的全部 callLlm 记录(进程内账本,随进程生命周期)
  const routes16 = routes15.get('/api/works/:id/telemetry', typedQuery(diagnosticQuerySchema), (c) => {
    const workId = c.req.param('id')
    if (!store.getWork(workId)) return c.json(errorBody('work-not-found', 'not found'), 404)
    const raw = c.req.queries()
    if (Object.values(raw).some(values => values.length !== 1)) return c.json(errorBody('invalid-input', 'invalid diagnostic query'), 400)
    const query = diagnosticQuerySchema.safeParse(c.req.query())
    if (!query.success) return c.json(errorBody('invalid-input', 'invalid diagnostic query'), 400)
    return contractJson(c, diagnosticResponseSchema, diagnosticsFor(workId, query.data))
  })

  const routes17 = routes16.post('/api/works/:id/approve', typedJson(approveRequestSchema), async (c) => {
    const body = await readJsonBody(c)
    if (!body.ok) return body.response
    const parsed = approveRequestSchema.safeParse(body.data)
    if (!parsed.success) {
      return c.json(
        { ...errorBody('invalid-input', 'invalid input'), issues: parsed.error.issues.map(({ path, code }) => ({ path, code, message: 'invalid field' })) },
        400,
      )
    }
    // creative 的「通过」只能走 select(恰好 1 方向);通用 approve 对它关闭
    if (parsed.data.kind === 'creative') {
      return c.json(
        errorBody(
          'direction-not-selected',
          'creative must be approved via POST .../artifacts/creative/select',
        ),
        409,
      )
    }
    try {
      const workId = c.req.param('id')
      pipeline.approve(workId, parsed.data.kind, parsed.data.chapter)
      return contractJson(c, pipelineStateSchema, pipeline.getState(workId))
    } catch (err) {
      return routeError(c, err)
    }
  })

  return routes17
}
