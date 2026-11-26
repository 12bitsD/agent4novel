import type { BeatSubmission, BeatVariantSelectionRequest } from '@agent4novel/contracts'
import { withDeadline } from './request-deadline.js'
import { encodedParam, readJson, rpcClient, rpcOptions } from './rpc-client.js'
export async function postBeatCommand(workId: string, submission: BeatSubmission): Promise<{ status: number; body: unknown }> {
  const operation = submission.operation === 'approve-beat' ? 'approve' : 'regenerate'
  return withDeadline(operation === 'approve' ? 30_000 : 920_000, async signal => {
    const response = submission.operation === 'approve-beat'
      ? await rpcClient.api.works[':id'].artifacts.beat.approve.$post({ param: { id: encodedParam(workId) }, json: submission.request }, rpcOptions(signal))
      : await rpcClient.api.works[':id'].artifacts.beat.regenerate.$post({ param: { id: encodedParam(workId) }, json: submission.request }, rpcOptions(signal))
    return { status: response.status, body: await readJson(response) }
  })
}

export async function postBeatVariantSelection(workId: string, request: BeatVariantSelectionRequest): Promise<{ status: number; body: unknown }> {
  return withDeadline(30_000, async signal => {
    const response = await rpcClient.api.works[':id'].artifacts.beat.select.$post({ param: { id: encodedParam(workId) }, json: request }, rpcOptions(signal))
    return { status: response.status, body: await readJson(response) }
  })
}
