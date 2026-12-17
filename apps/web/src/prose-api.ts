import type { ProseSubmission } from '@agent4novel/contracts'
import { withDeadline } from './request-deadline.js'
import { encodedParam, readJson, rpcClient, rpcOptions } from './rpc-client.js'
export async function postProseCommand(workId: string, submission: ProseSubmission): Promise<{ status: number; body: unknown }> {
  const operation = submission.operation === 'approve-prose' ? 'approve' : submission.operation === 'save-prose' ? 'save' : 'regenerate'
  return withDeadline(operation === 'regenerate' ? 920_000 : 30_000, async signal => {
    const response = submission.operation === 'approve-prose'
      ? await rpcClient.api.works[':id'].artifacts.prose.approve.$post({ param: { id: encodedParam(workId) }, json: submission.request }, rpcOptions(signal))
      : submission.operation === 'save-prose'
        ? await rpcClient.api.works[':id'].artifacts.prose.save.$post({ param: { id: encodedParam(workId) }, json: submission.request }, rpcOptions(signal))
        : await rpcClient.api.works[':id'].artifacts.prose.regenerate.$post({ param: { id: encodedParam(workId) }, json: submission.request }, rpcOptions(signal))
    return { status: response.status, body: await readJson(response) }
  })
}
