import type { ApiError, SettingArtifact, SettingApproveRequest, WorkView } from '@agent4novel/contracts'
import { apiErrorSchema, settingApproveResponseSchema, workViewSchema } from '@agent4novel/contracts'
import type { SettingReviewState } from './setting-review.js'
import { reduceSettingReview } from './setting-review.js'
import { withDeadline } from './request-deadline.js'
import { encodedParam, readJson, rpcClient, rpcOptions } from './rpc-client.js'

class SettingRequestError extends Error {
  constructor(readonly status: number, readonly details: ApiError) { super(details.message) }
}
export async function confirmSettingApproval(state: SettingReviewState): Promise<{ state: SettingReviewState; work?: WorkView }> {
  try {
    const work = await withDeadline(10_000, async (signal) => {
      const response = await rpcClient.api.works[':id'].$get({ param: { id: encodedParam(state.baseline.workId) } }, rpcOptions(signal))
      if (!response.ok) throw new Error('暂时无法读取服务器结果')
      const parsed = workViewSchema.parse(await readJson(response))
      if (parsed.id !== state.baseline.workId) throw new Error('服务器返回了不同作品')
      return parsed
    })
    return { state: reduceSettingReview(state, { type: 'readback', work }), work }
  } catch {
    return { state: reduceSettingReview(state, { type: 'readback-failed', message: '暂时无法确认服务器结果，请再次核对。' }) }
  }
}
export async function finishSettingApproval(state: SettingReviewState): Promise<{ state: SettingReviewState; work?: WorkView }> {
  if (state.phase !== 'submitting' || !state.submitted) return { state }
  let next: SettingReviewState
  try {
    const candidate = await postSettingApproval(state.baseline.workId, state.submitted.request)
    next = reduceSettingReview(state, { type: 'response', candidate })
  } catch (error) {
    next = error instanceof SettingRequestError && error.status >= 400 && error.status < 500
      ? reduceSettingReview(state, { type: 'rejected', status: error.status, error: error.details })
      : reduceSettingReview(state, { type: 'unknown', message: '通过结果尚未确认，正在核对服务器。' })
    if (error instanceof SettingRequestError && error.status === 409) return confirmSettingApproval(next)
  }
  return next.phase === 'reconciling' ? confirmSettingApproval(next) : { state: next }
}

export async function postSettingApproval(workId: string, request: SettingApproveRequest): Promise<SettingArtifact> {
  return withDeadline(30_000, async (signal) => {
    const response = await rpcClient.api.works[':id'].artifacts.setting.approve.$post({ param: { id: encodedParam(workId) }, json: request }, rpcOptions(signal))
    const body: unknown = await readJson(response)
    if (!response.ok) {
      const parsed = apiErrorSchema.safeParse(body)
      if (parsed.success) throw new SettingRequestError(response.status, parsed.data)
      throw new Error('服务器错误响应无法验证')
    }
    return settingApproveResponseSchema.parse(body)
  })
}
