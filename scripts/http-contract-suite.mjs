import assert from 'node:assert/strict'
import { createHash, randomUUID } from 'node:crypto'

const INVENTORY = [
  ['GET', '/api/config'],
  ['GET', '/api/health'],
  ['GET', '/api/works'],
  ['POST', '/api/works'],
  ['GET', '/api/works/:id'],
  ['PUT', '/api/works/:id/artifacts/creative'],
  ['POST', '/api/works/:id/artifacts/creative/select'],
  ['POST', '/api/works/:id/artifacts/creative/regenerate'],
  ['PUT', '/api/works/:id/artifacts/outline'],
  ['POST', '/api/works/:id/artifacts/outline/approve'],
  ['POST', '/api/works/:id/artifacts/setting/approve'],
  ['POST', '/api/works/:id/advance'],
  ['POST', '/api/works/:id/chapters/start'],
  ['GET', '/api/works/:id/telemetry'],
  ['POST', '/api/works/:id/approve'],
  ['GET', '/api/works/:id/artifacts/:kind/:chapter/versions/:version'],
  ['POST', '/api/works/:id/artifacts/beat/approve'],
  ['POST', '/api/works/:id/artifacts/beat/regenerate'],
  ['POST', '/api/works/:id/artifacts/beat/select'],
  ['POST', '/api/works/:id/artifacts/prose/approve'],
  ['POST', '/api/works/:id/artifacts/prose/regenerate'],
  ['POST', '/api/works/:id/artifacts/prose/save'],
  ['GET', '/api/works/:id/agent-config'],
  ['PUT', '/api/works/:id/agent-config'],
  ['POST', '/api/works/:id/agent-files'],
  ['GET', '/api/works/:id/agent-files/:fileId'],
  ['POST', '/api/works/:id/bad-examples'],
  ['GET', '/api/works/:id/bad-examples'],
  ['GET', '/api/works/:id/bad-examples/:sampleId'],
  ['GET', '/api/works/:id/setting-extensions/:requestId'],
  ['POST', '/api/works/:id/setting-extensions'],
  ['POST', '/api/works/:id/setting-extensions/:requestId/approve'],
  ['POST', '/api/works/:id/setting-extensions/:requestId/cancel'],
]

export async function runHttpContractSuite(target) {
  const fetchLike = typeof target === 'string'
    ? (path, init) => fetch(`${target.replace(/\/$/, '')}${path}`, init)
    : target
  const covered = new Set()
  let assertions = 0
  const check = (condition, message) => {
    assertions += 1
    assert.ok(condition, message)
  }
  const equal = (actual, expected, message) => {
    assertions += 1
    assert.deepEqual(actual, expected, message)
  }

  async function call(method, template, concretePath, { body, status = 200, rawBody } = {}) {
    covered.add(`${method} ${template}`)
    const init = { method, headers: {} }
    if (rawBody !== undefined) {
      init.headers['content-type'] = 'application/json'
      init.body = rawBody
    } else if (body !== undefined) {
      init.headers['content-type'] = 'application/json'
      init.body = JSON.stringify(body)
    }
    const response = await fetchLike(concretePath, init)
    const json = await response.json()
    equal(response.status, status, `${method} ${concretePath} -> ${response.status}: ${JSON.stringify(json)}`)
    return json
  }

  const config = await call('GET', '/api/config', '/api/config')
  equal(config.demo, true)
  equal(await call('GET', '/api/health', '/api/health'), { status: 'ok' })
  equal(await call('GET', '/api/works', '/api/works'), [])

  const work = await call('POST', '/api/works', '/api/works', { body: { seed: '契约冻结素材：雨夜旧桥发现线索。' }, status: 201 })
  check(work.id.length > 0)
  const base = `/api/works/${work.id}`
  const workPath = '/api/works/:id'
  const notFound = await call('GET', workPath, '/api/works/does-not-exist', { status: 404 })
  equal(notFound.code, 'work-not-found')

  const outcome1 = await call('POST', '/api/works/:id/advance', `${base}/advance`, { body: {} })
  equal(outcome1.kind, 'advanced')
  equal(outcome1.stepId, 'creative')

  let view = await call('GET', workPath, base)
  const headOf = (kind, chapter) => view.artifacts.find(a => a.kind === kind && (chapter === undefined ? a.chapter === undefined : a.chapter === chapter))
  let creative = headOf('creative')
  equal(creative.humanStatus, 'pending')
  check(creative.content.directions.length >= 1)

  const originalDirections = creative.content.directions
  const tampered = { content: { directions: originalDirections.slice(1) }, expectedHeadVersion: creative.version }
  if (tampered.content.directions.length === 0) tampered.content.directions = [{ ...originalDirections[0], directionId: 'forged-id' }]
  const assertErrorEnvelope = (json) => {
    check(typeof json.code === 'string' && json.code.length > 0 && typeof json.message === 'string' && typeof json.retryable === 'boolean' && !('detail' in json), `invalid error envelope: ${JSON.stringify(json)}`)
  }
  const tamperError = await call('PUT', '/api/works/:id/artifacts/creative', `${base}/artifacts/creative`, { body: tampered, status: 422 })
  assertErrorEnvelope(tamperError)
  equal(tamperError.code, 'invalid-content')

  creative = await call('PUT', '/api/works/:id/artifacts/creative', `${base}/artifacts/creative`, {
    body: { content: creative.content, expectedHeadVersion: creative.version },
  })
  equal(creative.version, 2)
  equal(creative.humanStatus, 'pending')

  creative = await call('POST', '/api/works/:id/artifacts/creative/regenerate', `${base}/artifacts/creative/regenerate`, {
    body: { expectedArtifactId: creative.id, expectedHeadVersion: creative.version, instructions: '加强冲突' },
  })
  equal(creative.version, 3)
  equal(creative.humanStatus, 'pending')

  const directionId = creative.content.directions[0].directionId
  creative = await call('POST', '/api/works/:id/artifacts/creative/select', `${base}/artifacts/creative/select`, {
    body: { directionId, expectedHeadVersion: creative.version },
  })
  equal(creative.humanStatus, 'approved')
  equal(creative.content.directions.length, 1)

  const outcome2 = await call('POST', '/api/works/:id/advance', `${base}/advance`, { body: {} })
  equal(outcome2.stepId, 'outline')
  view = await call('GET', workPath, base)
  let outline = headOf('outline')
  outline = await call('PUT', '/api/works/:id/artifacts/outline', `${base}/artifacts/outline`, {
    body: { content: outline.content, expectedHeadVersion: outline.version },
  })
  equal(outline.humanStatus, 'pending')
  const outlineApproval = await call('POST', '/api/works/:id/artifacts/outline/approve', `${base}/artifacts/outline/approve`, {
    body: { expectedArtifactId: outline.id, expectedHeadVersion: outline.version },
  })
  equal(outlineApproval.humanStatus, 'approved')

  const outcome3 = await call('POST', '/api/works/:id/advance', `${base}/advance`, { body: {} })
  equal(outcome3.stepId, 'setting')
  view = await call('GET', workPath, base)
  const setting = headOf('setting')
  const settingApproval = await call('POST', '/api/works/:id/artifacts/setting/approve', `${base}/artifacts/setting/approve`, {
    body: { content: setting.content, expectedHeadVersion: setting.version },
  })
  equal(settingApproval.humanStatus, 'approved')

  const outcome4 = await call('POST', '/api/works/:id/advance', `${base}/advance`, { body: {} })
  equal(outcome4.stepId, 'beat')
  view = await call('GET', workPath, base)
  let beat = headOf('beat', 1)
  const originalBeat = beat
  const regenBeat = await call('POST', '/api/works/:id/artifacts/beat/regenerate', `${base}/artifacts/beat/regenerate`, {
    body: { chapter: 1, expectedArtifactId: beat.id, expectedHeadVersion: beat.version, content: beat.content, instructions: '加快节奏' },
  })
  beat = regenBeat.artifact
  equal(beat.version, 2)
  const selected = await call('POST', '/api/works/:id/artifacts/beat/select', `${base}/artifacts/beat/select`, {
    body: {
      chapter: 1,
      expectedArtifactId: beat.id,
      expectedHeadVersion: beat.version,
      originalArtifactId: originalBeat.id,
      originalVersion: originalBeat.version,
      originalContent: originalBeat.content,
      choice: 'original',
    },
  })
  equal(selected.artifact.version, 3)
  equal(selected.artifact.humanStatus, 'pending')
  beat = selected.artifact

  const beatApproved = await call('POST', '/api/works/:id/artifacts/beat/approve', `${base}/artifacts/beat/approve`, {
    body: { chapter: 1, expectedArtifactId: beat.id, expectedHeadVersion: beat.version, content: beat.content },
  })
  equal(beatApproved.artifact.humanStatus, 'approved')

  const outcome5 = await call('POST', '/api/works/:id/advance', `${base}/advance`, { body: {} })
  equal(outcome5.stepId, 'prose')
  view = await call('GET', workPath, base)
  let prose = headOf('prose', 1)
  const emptyApprove = await call('POST', '/api/works/:id/artifacts/prose/approve', `${base}/artifacts/prose/approve`, {
    body: { chapter: 1, expectedArtifactId: prose.id, expectedHeadVersion: prose.version, content: { text: '  \n ' } },
    status: 422,
  })
  assertErrorEnvelope(emptyApprove)
  equal(emptyApprove.code, 'invalid-content')
  equal(emptyApprove.command.writeOutcome, 'not-committed')
  equal(emptyApprove.command.failureStage, 'input')

  const savedProse = await call('POST', '/api/works/:id/artifacts/prose/save', `${base}/artifacts/prose/save`, {
    body: { chapter: 1, expectedArtifactId: prose.id, expectedHeadVersion: prose.version, expectedHumanStatus: 'pending', content: { text: '第一章草稿正文。' } },
  })
  prose = savedProse.artifact
  equal(prose.version, 2)
  const regenProse = await call('POST', '/api/works/:id/artifacts/prose/regenerate', `${base}/artifacts/prose/regenerate`, {
    body: { chapter: 1, expectedArtifactId: prose.id, expectedHeadVersion: prose.version, content: prose.content, instructions: '润色' },
  })
  prose = regenProse.artifact
  equal(prose.humanStatus, 'pending')

  const approvedProse = await call('POST', '/api/works/:id/artifacts/prose/approve', `${base}/artifacts/prose/approve`, {
    body: { chapter: 1, expectedArtifactId: prose.id, expectedHeadVersion: prose.version, content: { text: '第一章最终定稿正文，足够非空。' } },
  })
  prose = approvedProse.artifact
  equal(prose.humanStatus, 'approved')
  equal(prose.content.text, '第一章最终定稿正文，足够非空。')

  const lateSave = await call('POST', '/api/works/:id/artifacts/prose/save', `${base}/artifacts/prose/save`, {
    body: { chapter: 1, expectedArtifactId: prose.id, expectedHeadVersion: prose.version, expectedHumanStatus: 'pending', content: { text: '迟到草稿' } },
    status: 409,
  })
  equal(lateSave.code, 'version-conflict')

  const historical = await call('GET', '/api/works/:id/artifacts/:kind/:chapter/versions/:version', `${base}/artifacts/prose/1/versions/2?artifactId=${encodeURIComponent(savedProse.artifact.id)}`)
  equal(historical.content.text, '第一章草稿正文。')
  const badHistory = await call('GET', '/api/works/:id/artifacts/:kind/:chapter/versions/:version', `${base}/artifacts/prose/abc/versions/2?artifactId=x`, { status: 400 })
  assertErrorEnvelope(badHistory)
  equal(badHistory.code, 'invalid-input')
  const badTelemetry = await call('GET', '/api/works/:id/telemetry', `${base}/telemetry?requestId=not-a-uuid`, { status: 400 })
  assertErrorEnvelope(badTelemetry)
  equal(badTelemetry.code, 'invalid-input')

  const legacyApprove = await call('POST', '/api/works/:id/approve', `${base}/approve`, { body: { kind: 'prose', chapter: 1 }, status: 409 })
  equal(legacyApprove.code, 'prose-approval-required')

  const telemetry = await call('GET', '/api/works/:id/telemetry', `${base}/telemetry`)
  check(Array.isArray(telemetry.telemetry) && Array.isArray(telemetry.commands))

  const editedProse = await call('POST', '/api/works/:id/artifacts/prose/save', `${base}/artifacts/prose/save`, {
    body: { chapter: 1, expectedArtifactId: prose.id, expectedHeadVersion: prose.version, expectedHumanStatus: 'approved', content: { text: `${prose.content.text}\n补记一笔。` } },
  })
  prose = editedProse.artifact
  equal(prose.humanStatus, 'approved')

  const outcomeCh2 = await call('POST', '/api/works/:id/chapters/start', `${base}/chapters/start`, {
    body: { chapter: 2, expectedPreviousProseId: prose.id, expectedPreviousProseVersion: prose.version },
  })
  equal(outcomeCh2.kind, 'advanced')
  equal(outcomeCh2.stepId, 'beat')

  const promptFile = await call('POST', '/api/works/:id/agent-files', `${base}/agent-files`, {
    body: { requestId: randomUUID(), kind: 'prompt', text: '保持语言克制，少用排比。' },
  })
  check(promptFile.id.length > 0 && promptFile.sha256.length === 64)
  const readFile = await call('GET', '/api/works/:id/agent-files/:fileId', `${base}/agent-files/${promptFile.id}`)
  equal(readFile.file.id, promptFile.id)
  const wrappedPrompt = '---\nname: author-prompt\ndescription: Author writing guidance\n---\n保持语言克制，少用排比。'
  equal(readFile.text, wrappedPrompt)
  equal(promptFile.sha256, createHash('sha256').update(wrappedPrompt).digest('hex'))
  equal(promptFile.byteLength, Buffer.byteLength(wrappedPrompt))

  const configView = await call('GET', '/api/works/:id/agent-config', `${base}/agent-config`)
  equal(configView.revision, 0)
  const savedConfig = await call('PUT', '/api/works/:id/agent-config', `${base}/agent-config`, {
    body: {
      requestId: randomUUID(),
      expectedRevision: 0,
      document: { preferences: { style: '克制' }, defaults: { systemPromptRef: promptFile.id }, steps: {} },
    },
  })
  equal(savedConfig.revision, 1)

  const badRequest = {
    requestId: randomUUID(),
    chapter: 1,
    sourceArtifactId: prose.id,
    sourceVersion: prose.version,
    sourceHash: createHash('sha256').update(prose.content.text).digest('hex'),
    start: 0,
    end: 4,
    text: prose.content.text.slice(0, 4),
    note: '契约坏例',
  }
  const sample = await call('POST', '/api/works/:id/bad-examples', `${base}/bad-examples`, { body: badRequest })
  equal(sample.text, badRequest.text)
  const samplePage = await call('GET', '/api/works/:id/bad-examples', `${base}/bad-examples?chapter=1`)
  equal(samplePage.items.length, 1)
  const sampleRead = await call('GET', '/api/works/:id/bad-examples/:sampleId', `${base}/bad-examples/${sample.id}`)
  equal(sampleRead.id, sample.id)

  const extWork = await call('POST', '/api/works', '/api/works', { body: { seed: '设定扩展契约作品' }, status: 201 })
  const extBase = `/api/works/${extWork.id}`
  await call('POST', '/api/works/:id/advance', `${extBase}/advance`, { body: {} })
  let extView = await call('GET', workPath, extBase)
  let extCreative = extView.artifacts.find(a => a.kind === 'creative')
  await call('POST', '/api/works/:id/artifacts/creative/select', `${extBase}/artifacts/creative/select`, {
    body: { directionId: extCreative.content.directions[0].directionId, expectedHeadVersion: extCreative.version },
  })
  await call('POST', '/api/works/:id/advance', `${extBase}/advance`, { body: {} })
  extView = await call('GET', workPath, extBase)
  const extOutline = extView.artifacts.find(a => a.kind === 'outline')
  await call('POST', '/api/works/:id/artifacts/outline/approve', `${extBase}/artifacts/outline/approve`, {
    body: { expectedArtifactId: extOutline.id, expectedHeadVersion: extOutline.version },
  })
  await call('POST', '/api/works/:id/advance', `${extBase}/advance`, { body: {} })
  extView = await call('GET', workPath, extBase)
  const extSetting = extView.artifacts.find(a => a.kind === 'setting')
  await call('POST', '/api/works/:id/artifacts/setting/approve', `${extBase}/artifacts/setting/approve`, {
    body: { content: extSetting.content, expectedHeadVersion: extSetting.version },
  })
  const expectedBase = { artifactId: extSetting.id, version: extSetting.version }
  const proposeReq = {
    requestId: randomUUID(),
    expectedBase,
    extension: { title: '补充设定', items: [{ title: '旧桥规则', content: '每逢雨夜显现刻痕。' }] },
  }
  const proposed = await call('POST', '/api/works/:id/setting-extensions', `${extBase}/setting-extensions`, { body: proposeReq, status: 201 })
  equal(proposed.outcome, 'success')
  const extResource = await call('GET', '/api/works/:id/setting-extensions/:requestId', `${extBase}/setting-extensions/${proposeReq.requestId}`)
  equal(extResource.status, 'pending')
  const approvedExt = await call('POST', '/api/works/:id/setting-extensions/:requestId/approve', `${extBase}/setting-extensions/${proposeReq.requestId}/approve`, {
    body: { requestId: proposeReq.requestId, expectedBase },
  })
  check(approvedExt.candidate !== null)
  const replayedExt = await call('POST', '/api/works/:id/setting-extensions/:requestId/approve', `${extBase}/setting-extensions/${proposeReq.requestId}/approve`, {
    body: { requestId: proposeReq.requestId, expectedBase },
  })
  equal(replayedExt.candidate, approvedExt.candidate)

  const cancelReq = {
    requestId: randomUUID(),
    expectedBase: approvedExt.candidate,
    extension: { title: '待取消扩展', items: [{ title: '临时规则', content: '不纳入正式设定。' }] },
  }
  await call('POST', '/api/works/:id/setting-extensions', `${extBase}/setting-extensions`, { body: cancelReq, status: 201 })
  const cancelledExt = await call('POST', '/api/works/:id/setting-extensions/:requestId/cancel', `${extBase}/setting-extensions/${cancelReq.requestId}/cancel`, {
    body: { requestId: cancelReq.requestId, expectedBase: cancelReq.expectedBase },
  })
  equal(cancelledExt.candidate, null)

  const malformed = await call('POST', '/api/works', '/api/works', { rawBody: '{not-json', status: 400 })
  equal(malformed.code, 'bad-json')

  const list = await call('GET', '/api/works', '/api/works')
  equal(list.length, 2)

  const missing = INVENTORY.filter(([m, p]) => !covered.has(`${m} ${p}`))
  equal(missing, [], `uncovered routes: ${JSON.stringify(missing)}`)
  return { covered, assertions }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const urlIndex = process.argv.indexOf('--url')
  const target = urlIndex >= 0 ? process.argv[urlIndex + 1] : 'http://127.0.0.1:8787'
  const result = await runHttpContractSuite(target)
  console.log(`PASS: ${result.covered.size} routes, ${result.assertions} assertions against ${target}`)
}
