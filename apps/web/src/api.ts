import { outlineApprovalRequestSchema, outlineApprovalResponseSchema, matchesOutlineApprovalResponse, type OutlineApprovalRequest, type OutlineApprovalResponse } from '@agent4novel/contracts'
import type {
  Artifact, ArtifactKind, AdvanceOutcomeDto, CreativeContent, OutlineDraft,
  Work, WorkSummary, WorkView, StartChapterRequest, WorkCreateRequest,
  CreativeDraftRequest, SelectCreativeRequest, OutlineDraftRequest, ApproveRequest, CreativeRegenerateRequest, HttpError,
  DiagnosticQuery, DiagnosticResponse,
} from '@agent4novel/contracts'
import {
  advanceOutcomeDtoSchema, workViewSchema, workSchema, workListResponseSchema,
  artifactSchema, pipelineStateSchema, appConfigSchema, httpErrorSchema, matchesStartChapterResponse,
  healthSchema, diagnosticQuerySchema, diagnosticResponseSchema,
} from '@agent4novel/contracts'
import { withDeadline } from './request-deadline.js'
import { badExampleRequestSchema, badExampleSchema, badExamplePageSchema, badExampleQuerySchema, matchesBadExample,
  type BadExampleRequest, type BadExampleQuery } from '@agent4novel/contracts'
import { authorConfigViewSchema, authorConfigReceiptSchema, authorConfigSaveSchema, agentFileSchema, agentFileReadSchema, agentFileUploadSchema,
  managedAgentFileText, type AuthorConfigSave, type AgentFileUpload } from '@agent4novel/contracts'
import { creativeRegenerateRequestSchema } from '@agent4novel/contracts'
import { encodedParam, readJson, rpcClient, rpcOptions, type RpcResponse } from './rpc-client.js'
export type { AdvanceOutcomeDto, StartChapterRequest, AppConfig } from '@agent4novel/contracts'

function invalidResponse(write: boolean): Error {
  return Object.assign(new Error('服务器响应无效，请核对作品后再重试'), {
    code: 'invalid-response', ...(write ? { writeOutcome: 'unknown' } : {}),
  })
}

function validate<T>(schema: { safeParse: (data: unknown) => { success: true; data: T } | { success: false } },
  data: unknown, matches: (result: T) => boolean = () => true, write = false): T {
  const parsed = schema.safeParse(data)
  if (!parsed.success || !matches(parsed.data)) throw invalidResponse(write)
  return parsed.data
}

async function request(call: Promise<RpcResponse>, url: string, method = 'GET', matchesError: (error: HttpError) => boolean = () => true): Promise<unknown> {
  const write = method !== 'GET'
  const res = await call
  let body: unknown
  try { body = await readJson(res) } catch { throw invalidResponse(write) }
  if (!res.ok) {
    const parsed = httpErrorSchema.safeParse(body)
    if (!parsed.success || !matchesError(parsed.data)) throw invalidResponse(write)
    const error = parsed.data
    const requestedWork = /^\/api\/works\/([^/?]+)/.exec(url)?.[1]
    if ('command' in error && error.command.kind === 'execution-result' && requestedWork !== undefined
      && error.command.target.workId !== decodeURIComponent(requestedWork)) throw invalidResponse(write)
    // A valid command envelope can still report an unknown write, even with a 4xx status.
    const unknownWrite = 'command' in error && error.command.writeOutcome === 'unknown'
    throw Object.assign(new Error(error.message), error,
      unknownWrite ? { writeOutcome: 'unknown' } : { status: res.status })
  }
  return body
}

function post(call: Promise<RpcResponse>, url: string): Promise<unknown> {
  return request(call, url, 'POST')
}

export async function getConfig() {
  return validate(appConfigSchema, await request(rpcClient.api.config.$get(), '/api/config'))
}
async function configRequest(call: (signal: AbortSignal) => Promise<RpcResponse>, url: string, method = 'GET'): Promise<unknown> {
  try {
    return await withDeadline(method === 'GET' ? 10_000 : 30_000, signal => request(call(signal), url, method))
  } catch (error) {
    const status = (error as { status?: number })?.status
    if (method !== 'GET' && (status === undefined || status >= 500)) throw Object.assign(new Error('配置写入结果尚未确认，请保留原请求并核对'), { writeOutcome: 'unknown' })
    throw error
  }
}
const configBase = (workId: string) => `/api/works/${encodeURIComponent(workId)}`
export async function markBadExample(workId: string, input: BadExampleRequest) {
  const request = badExampleRequestSchema.parse(input)
  const url = `${configBase(workId)}/bad-examples`
  return validate(badExampleSchema, await configRequest(signal => rpcClient.api.works[':id']['bad-examples'].$post({ param: { id: encodedParam(workId) }, json: request }, rpcOptions(signal)), url, 'POST'), result => matchesBadExample(result, workId, request), true)
}
export async function getBadExample(workId: string, id: string) {
  const url = `${configBase(workId)}/bad-examples/${encodedParam(id)}`
  return validate(badExampleSchema, await configRequest(signal => rpcClient.api.works[':id']['bad-examples'][':sampleId'].$get({ param: { id: encodedParam(workId), sampleId: encodedParam(id) } }, rpcOptions(signal)), url), result => result.workId === workId && result.id === id)
}
export async function listBadExamples(workId: string, input: BadExampleQuery = {}) {
  const query = badExampleQuerySchema.parse(input), params = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)]))
  const url = `${configBase(workId)}/bad-examples${params.size ? `?${params}` : ''}`
  return validate(badExamplePageSchema, await configRequest(signal => rpcClient.api.works[':id']['bad-examples'].$get({ param: { id: encodedParam(workId) }, query: Object.fromEntries(params) }, rpcOptions(signal)), url), result => result.workId === workId && result.chapter === query.chapter && result.after === query.after)
}
export const textHash = (text: string) => fileHash(new TextEncoder().encode(text))
export async function getAuthorConfig(workId: string) {
  const url = `${configBase(workId)}/agent-config`
  return validate(authorConfigViewSchema, await configRequest(signal => rpcClient.api.works[':id']['agent-config'].$get({ param: { id: encodedParam(workId) } }, rpcOptions(signal)), url), result => result.workId === workId)
}
export async function saveAuthorConfig(workId: string, input: AuthorConfigSave) {
  const request = authorConfigSaveSchema.parse(input)
  const url = `${configBase(workId)}/agent-config`
  return validate(authorConfigReceiptSchema, await configRequest(signal => rpcClient.api.works[':id']['agent-config'].$put({ param: { id: encodedParam(workId) }, json: request }, rpcOptions(signal)), url, 'PUT'), result => result.workId === workId
    && result.requestId === request.requestId && result.revision === request.expectedRevision + 1 && JSON.stringify(result.document) === JSON.stringify(request.document), true)
}
export async function uploadAgentFile(workId: string, input: AgentFileUpload) {
  const request = agentFileUploadSchema.parse(input)
  const bytes = new TextEncoder().encode(managedAgentFileText(input.kind, input.text))
  const hash = await fileHash(bytes)
  const url = `${configBase(workId)}/agent-files`
  return validate(agentFileSchema, await configRequest(signal => rpcClient.api.works[':id']['agent-files'].$post({ param: { id: encodedParam(workId) }, json: request }, rpcOptions(signal)), url, 'POST'), result => result.workId === workId
    && result.id === request.requestId && result.kind === request.kind && result.sha256 === hash && result.byteLength === bytes.length, true)
}
async function fileHash(bytes: Uint8Array): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', bytes as BufferSource)
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('')
}
export async function getAgentFile(workId: string, id: string) {
  const url = `${configBase(workId)}/agent-files/${encodedParam(id)}`
  const result = validate(agentFileReadSchema, await configRequest(signal => rpcClient.api.works[':id']['agent-files'][':fileId'].$get({ param: { id: encodedParam(workId), fileId: encodedParam(id) } }, rpcOptions(signal)), url), result => result.file.workId === workId && result.file.id === id)
  const bytes = new TextEncoder().encode(result.text)
  if (result.file.byteLength !== bytes.length || result.file.sha256 !== await fileHash(bytes)) throw invalidResponse(false)
  return result
}
export async function listWorks(): Promise<WorkSummary[]> {
  return validate(workListResponseSchema, await request(rpcClient.api.works.$get(), '/api/works'))
}
export async function getWork(id: string): Promise<WorkView> {
  const url = `/api/works/${encodedParam(id)}`
  return withDeadline(10_000, async signal => validate(workViewSchema,
    await request(rpcClient.api.works[':id'].$get({ param: { id: encodedParam(id) } }, rpcOptions(signal)), url), result => result.id === id))
}
export async function createWork(input: WorkCreateRequest): Promise<Work> {
  return validate(workSchema, await post(rpcClient.api.works.$post({ json: input }), '/api/works'), result => result.seed === input.seed, true)
}

async function writeArtifact(workId: string, kind: 'creative' | 'outline', status: 'pending' | 'approved', path: string,
  method: 'PUT' | 'POST', call: (signal: AbortSignal) => Promise<RpcResponse>): Promise<Artifact> {
  const url = `${configBase(workId)}/artifacts/${kind}${path}`
  return withDeadline(30_000, async signal => validate(artifactSchema,
    await request(call(signal), url, method, error => !('command' in error)),
    result => result.workId === workId && result.kind === kind && result.chapter === undefined && result.humanStatus === status, true))
}

// 保存全部方向，保持 pending；409 时调用者保留编辑内容。
export function saveCreativeDraft(workId: string, content: CreativeContent, expectedHeadVersion: number): Promise<Artifact> {
  return writeArtifact(workId, 'creative', 'pending', '', 'PUT', signal => rpcClient.api.works[':id'].artifacts.creative.$put({
    param: { id: encodedParam(workId) }, json: { content, expectedHeadVersion } satisfies CreativeDraftRequest,
  }, rpcOptions(signal)))
}
export function selectCreativeDirection(workId: string, directionId: string, expectedHeadVersion: number): Promise<Artifact> {
  return writeArtifact(workId, 'creative', 'approved', '/select', 'POST', signal => rpcClient.api.works[':id'].artifacts.creative.select.$post({
    param: { id: encodedParam(workId) }, json: { directionId, expectedHeadVersion } satisfies SelectCreativeRequest,
  }, rpcOptions(signal)))
}
export async function regenerateCreative(workId: string, input: CreativeRegenerateRequest): Promise<Artifact> {
  const frozen = creativeRegenerateRequestSchema.parse(input)
  const expectedVersion = (frozen.expectedHeadVersion ?? 0) + 1
  return withDeadline(920_000, async signal => validate(artifactSchema,
    await request(rpcClient.api.works[':id'].artifacts.creative.regenerate.$post({ param: { id: encodedParam(workId) }, json: frozen }, rpcOptions(signal)), `${configBase(workId)}/artifacts/creative/regenerate`, 'POST'), result => result.workId === workId && result.kind === 'creative' && result.chapter === undefined
      && result.humanStatus === 'pending' && result.version === expectedVersion
      && (frozen.expectedArtifactId === null || result.id !== frozen.expectedArtifactId), true))
}
export async function advance(workId: string): Promise<AdvanceOutcomeDto> {
  const url = `${configBase(workId)}/advance`
  return withDeadline(1_820_000, async signal => validate(advanceOutcomeDtoSchema,
    await request(rpcClient.api.works[':id'].advance.$post({ param: { id: encodedParam(workId) } }, rpcOptions(signal)), url, 'POST'),
    result => result.state.workId === workId, true))
}
export async function startChapter(workId: string, input: StartChapterRequest): Promise<AdvanceOutcomeDto> {
  const url = `${configBase(workId)}/chapters/start`
  return withDeadline(1_820_000, async signal => validate(advanceOutcomeDtoSchema,
    await request(rpcClient.api.works[':id'].chapters.start.$post({ param: { id: encodedParam(workId) }, json: input }, rpcOptions(signal)), url, 'POST', error => matchesStartChapterResponse(error, workId, input.chapter)),
    result => matchesStartChapterResponse(result, workId, input.chapter), true))
}
export function saveOutlineDraft(workId: string, content: OutlineDraft, expectedHeadVersion: number): Promise<Artifact> {
  return writeArtifact(workId, 'outline', 'pending', '', 'PUT', signal => rpcClient.api.works[':id'].artifacts.outline.$put({
    param: { id: encodedParam(workId) }, json: { content, expectedHeadVersion } satisfies OutlineDraftRequest,
  }, rpcOptions(signal)))
}
export async function approveArtifact(workId: string, kind: ArtifactKind) {
  const url = `${configBase(workId)}/approve`
  return validate(pipelineStateSchema, await post(rpcClient.api.works[':id'].approve.$post({ param: { id: encodedParam(workId) }, json: { kind } satisfies ApproveRequest }), url),
    result => result.workId === workId, true)
}

export async function approveOutline(workId: string, input: OutlineApprovalRequest): Promise<OutlineApprovalResponse> {
  const frozen = outlineApprovalRequestSchema.parse(input)
  const url = `${configBase(workId)}/artifacts/outline/approve`
  const body = await withDeadline(30_000, signal => request(rpcClient.api.works[':id'].artifacts.outline.approve.$post({ param: { id: encodedParam(workId) }, json: frozen }, rpcOptions(signal)), url, 'POST', error => !('command' in error)))
  return validate(outlineApprovalResponseSchema, body, result => matchesOutlineApprovalResponse(workId, frozen, result), true)
}

export async function getHealth(): Promise<{ status: 'ok' }> {
  return withDeadline(3_000, async signal => validate(healthSchema,
    await request(rpcClient.api.health.$get(undefined, rpcOptions(signal)), '/api/health')))
}

export async function getWorkDiagnostics(workId: string, query: DiagnosticQuery = {}): Promise<DiagnosticResponse> {
  const parsedQuery = diagnosticQuerySchema.parse(query)
  const url = `${configBase(workId)}/telemetry`
  return withDeadline(10_000, async signal => validate(diagnosticResponseSchema,
    await request(rpcClient.api.works[':id'].telemetry.$get({
      param: { id: encodedParam(workId) }, query: parsedQuery,
    }, rpcOptions(signal)), url),
    result => result.workId === workId))
}
