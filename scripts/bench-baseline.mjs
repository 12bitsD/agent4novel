import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { performance } from 'node:perf_hooks'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const cliBin = join(root, 'apps/cli/bin/a4n')

function parseArgs(argv) {
  const options = { url: '', works: 20, iterations: 200, out: '', label: 'baseline', impl: 'python', coldStarts: 15 }
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i]
    if (arg === '--help' || arg === '-h') {
      console.log('Usage: node scripts/bench-baseline.mjs [--url <baseUrl>] [--impl python|ts] [--works N] [--iterations N] [--cold-starts N] [--label NAME] [--out FILE]')
      process.exit(0)
    }
    if (arg === '--url') options.url = argv[++i]
    else if (arg === '--impl') { options.impl = argv[++i]; if (options.impl === 'ts-prod') options.impl = 'ts-prod' }
    else if (arg === '--works') options.works = Number(argv[++i])
    else if (arg === '--iterations') options.iterations = Number(argv[++i])
    else if (arg === '--cold-starts') options.coldStarts = Number(argv[++i])
    else if (arg === '--label') options.label = argv[++i]
    else if (arg === '--out') options.out = argv[++i]
    else throw new Error(`unknown argument: ${arg}`)
  }
  assert.ok(['python', 'ts', 'ts-prod'].includes(options.impl), '--impl must be python, ts or ts-prod')
  assert.ok(Number.isSafeInteger(options.works) && options.works >= 1, '--works must be >= 1')
  assert.ok(Number.isSafeInteger(options.iterations) && options.iterations >= 1, '--iterations must be >= 1')
  return options
}

function percentile(sorted, p) {
  const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil((p / 100) * sorted.length) - 1))
  return sorted[index]
}

function summarize(samplesMs) {
  const sorted = [...samplesMs].sort((a, b) => a - b)
  const total = samplesMs.reduce((sum, value) => sum + value, 0)
  return {
    count: samplesMs.length,
    meanMs: Number((total / samplesMs.length).toFixed(3)),
    p50Ms: Number(percentile(sorted, 50).toFixed(3)),
    p95Ms: Number(percentile(sorted, 95).toFixed(3)),
    p99Ms: Number(percentile(sorted, 99).toFixed(3)),
    minMs: Number(sorted[0].toFixed(3)),
    maxMs: Number(sorted[sorted.length - 1].toFixed(3)),
    opsPerSec: Number(((samplesMs.length * 1000) / total).toFixed(1)),
  }
}

async function timed(samplesMs, fn) {
  const started = performance.now()
  await fn()
  samplesMs.push(performance.now() - started)
}

async function requestJson(url, init = {}, expectedStatus = 200) {
  const response = await fetch(url, init)
  const body = await response.json()
  assert.equal(response.status, expectedStatus, `${init.method ?? 'GET'} ${url} -> ${response.status}: ${JSON.stringify(body)}`)
  return body
}

function benchEnv(folder, extra = {}) {
  return {
    PATH: process.env.PATH,
    HOME: process.env.HOME,
    TMPDIR: process.env.TMPDIR,
    A4N_DATA_DIR: join(folder, 'data'),
    A4N_HOST: '127.0.0.1',
    A4N_PORT: '0',
    A4N_SEED_DEMO: '0',
    A4N_SERVE_WEB: '1',
    A4N_MODEL: '',
    LONGCAT_API_KEY: '',
    DEEPSEEK_API_KEY: '',
    KIMI_API_KEY: '',
    MOONSHOT_API_KEY: '',
    ...extra,
  }
}

async function startBenchServer(folder, impl, webRoot) {
  const command = impl === 'ts-prod'
    ? [process.execPath, [join(root, 'apps/server/dist/start.js')]]
    : impl === 'ts'
      ? ['pnpm', ['--filter', '@agent4novel/server', 'exec', 'tsx', 'src/start.ts']]
      : ['uv', ['run', '--directory', join(root, 'apps/server-py'), 'python', '-m', 'agent4novel_server.main']]
  const child = spawn(command[0], command[1], {
    cwd: root,
    env: benchEnv(folder, { A4N_WEB_ROOT: webRoot }),
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let output = ''
  let stderr = ''
  child.stderr.on('data', chunk => { stderr += chunk })
  const port = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`bench server startup deadline: ${stderr}`)), 20_000)
    child.once('error', error => { clearTimeout(timer); reject(error) })
    child.once('exit', code => { clearTimeout(timer); reject(new Error(`bench server exited (${code}): ${stderr}`)) })
    child.stdout.on('data', chunk => {
      output += chunk
      const match = /server listening on http:\/\/127\.0\.0\.1:(\d+)/.exec(output)
      if (match) { clearTimeout(timer); resolve(Number(match[1])) }
    })
  })
  const stop = () => new Promise(resolve => {
    if (child.exitCode !== null || child.signalCode !== null) return resolve()
    const timer = setTimeout(() => child.kill('SIGKILL'), 8_000)
    child.once('close', () => { clearTimeout(timer); resolve() })
    child.kill('SIGTERM')
  })
  return { url: `http://127.0.0.1:${port}`, stop }
}

function runOnce(command, args, env, input, cwd = root) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd, env, stdio: ['pipe', 'ignore', 'pipe'] })
    let stderr = ''
    child.stderr.on('data', chunk => { stderr += chunk })
    child.once('error', reject)
    child.on('close', () => resolve(stderr))
    if (input !== undefined) child.stdin.end(input)
    else child.stdin.end()
  })
}

const options = parseArgs(process.argv.slice(2))
const folder = await mkdtemp(join(tmpdir(), 'a4n-bench-'))
let server
try {
  const webRoot = join(root, 'apps/web/dist')
  await mkdir(webRoot, { recursive: true })
  await writeFile(join(webRoot, 'index.html'), '<!doctype html><div id="root"></div>')
  const baseUrl = options.url || (server = await startBenchServer(folder, options.impl, webRoot)).url
  const jsonPost = body => ({ method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })
  const jsonPut = body => ({ method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

  const workIds = []
  for (let i = 0; i < options.works; i += 1) {
    const work = await requestJson(`${baseUrl}/api/works`, jsonPost({ seed: `基准作品 ${i}：雨夜旧桥发现线索，主角追查真相。` }), 201)
    workIds.push(work.id)
    await requestJson(`${baseUrl}/api/works/${work.id}/advance`, jsonPost({}))
  }

  const metrics = {}
  const healthSamples = []
  for (let i = 0; i < options.iterations; i += 1) {
    await timed(healthSamples, () => requestJson(`${baseUrl}/api/health`))
  }
  metrics.health = summarize(healthSamples)

  const staticSamples = []
  for (let i = 0; i < options.iterations; i += 1) {
    await timed(staticSamples, async () => {
      const res = await fetch(`${baseUrl}/`)
      assert.equal(res.status, 200)
      await res.text()
    })
  }
  metrics.staticIndex = summarize(staticSamples)

  const listSamples = []
  for (let i = 0; i < options.iterations; i += 1) {
    await timed(listSamples, () => requestJson(`${baseUrl}/api/works`))
  }
  metrics.listWorks = summarize(listSamples)

  const getSamples = []
  for (let i = 0; i < options.iterations; i += 1) {
    const id = workIds[i % workIds.length]
    await timed(getSamples, () => requestJson(`${baseUrl}/api/works/${id}`))
  }
  metrics.getWork = summarize(getSamples)

  const view = await requestJson(`${baseUrl}/api/works/${workIds[0]}`)
  let creativeHead = view.artifacts.find(artifact => artifact.kind === 'creative')
  assert.ok(creativeHead, 'expected pending creative head after demo advance')
  const saveSamples = []
  for (let i = 0; i < options.iterations; i += 1) {
    await timed(saveSamples, async () => {
      creativeHead = await requestJson(`${baseUrl}/api/works/${workIds[0]}/artifacts/creative`, jsonPut({
        content: creativeHead.content,
        expectedHeadVersion: creativeHead.version,
      }))
    })
  }
  metrics.saveCreativeCas = summarize(saveSamples)

  // Dedicated outline approve (CAS + gate transition) and prose save/finalize on a fully bootstrapped work.
  const gateWork = await requestJson(`${baseUrl}/api/works`, jsonPost({ seed: '审批与定稿基准作品' }), 201)
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/advance`, jsonPost({}))
  const gateCreative = (await requestJson(`${baseUrl}/api/works/${gateWork.id}`)).artifacts.find(a => a.kind === 'creative')
  const approveCreativeSamples = []
  const nOps = Math.min(options.iterations, 60)
  for (let i = 0; i < nOps; i += 1) {
    const w = await requestJson(`${baseUrl}/api/works`, jsonPost({ seed: `选定基准 ${i}` }), 201)
    await requestJson(`${baseUrl}/api/works/${w.id}/advance`, jsonPost({}))
    const c = (await requestJson(`${baseUrl}/api/works/${w.id}`)).artifacts.find(a => a.kind === 'creative')
    await timed(approveCreativeSamples, () => requestJson(`${baseUrl}/api/works/${w.id}/artifacts/creative/select`, jsonPost({
      directionId: c.content.directions[0].directionId,
      expectedHeadVersion: c.version,
    })))
  }
  metrics.selectCreative = summarize(approveCreativeSamples)
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/artifacts/creative/select`, jsonPost({
    directionId: gateCreative.content.directions[0].directionId,
    expectedHeadVersion: gateCreative.version,
  }))
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/advance`, jsonPost({}))
  let outlineHead = (await requestJson(`${baseUrl}/api/works/${gateWork.id}`)).artifacts.find(a => a.kind === 'outline')
  const saveOutlineSamples = []
  for (let i = 0; i < nOps; i += 1) {
    await timed(saveOutlineSamples, async () => {
      outlineHead = await requestJson(`${baseUrl}/api/works/${gateWork.id}/artifacts/outline`, jsonPut({
        content: outlineHead.content,
        expectedHeadVersion: outlineHead.version,
      }))
    })
  }
  metrics.saveOutlineCas = summarize(saveOutlineSamples)
  const approveOutlineSamples = []
  for (let i = 0; i < nOps; i += 1) {
    const w = await requestJson(`${baseUrl}/api/works`, jsonPost({ seed: `大纲审批 ${i}` }), 201)
    await requestJson(`${baseUrl}/api/works/${w.id}/advance`, jsonPost({}))
    const c = (await requestJson(`${baseUrl}/api/works/${w.id}`)).artifacts.find(a => a.kind === 'creative')
    await requestJson(`${baseUrl}/api/works/${w.id}/artifacts/creative/select`, jsonPost({ directionId: c.content.directions[0].directionId, expectedHeadVersion: c.version }))
    await requestJson(`${baseUrl}/api/works/${w.id}/advance`, jsonPost({}))
    const o = (await requestJson(`${baseUrl}/api/works/${w.id}`)).artifacts.find(a => a.kind === 'outline')
    await timed(approveOutlineSamples, () => requestJson(`${baseUrl}/api/works/${w.id}/artifacts/outline/approve`, jsonPost({
      expectedArtifactId: o.id,
      expectedHeadVersion: o.version,
    })))
  }
  metrics.approveOutline = summarize(approveOutlineSamples)

  await requestJson(`${baseUrl}/api/works/${gateWork.id}/artifacts/outline/approve`, jsonPost({
    expectedArtifactId: outlineHead.id,
    expectedHeadVersion: outlineHead.version,
  }))
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/advance`, jsonPost({}))
  const settingHead = (await requestJson(`${baseUrl}/api/works/${gateWork.id}`)).artifacts.find(a => a.kind === 'setting')
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/artifacts/setting/approve`, jsonPost({ content: settingHead.content, expectedHeadVersion: settingHead.version }))
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/advance`, jsonPost({}))
  const beatHead = (await requestJson(`${baseUrl}/api/works/${gateWork.id}`)).artifacts.find(a => a.kind === 'beat' && a.chapter === 1)
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/artifacts/beat/approve`, jsonPost({
    chapter: 1, expectedArtifactId: beatHead.id, expectedHeadVersion: beatHead.version, content: beatHead.content,
  }))
  await requestJson(`${baseUrl}/api/works/${gateWork.id}/advance`, jsonPost({}))
  let proseHead = (await requestJson(`${baseUrl}/api/works/${gateWork.id}`)).artifacts.find(a => a.kind === 'prose' && a.chapter === 1)
  const saveProseSamples = []
  for (let i = 0; i < nOps; i += 1) {
    await timed(saveProseSamples, async () => {
      const res = await requestJson(`${baseUrl}/api/works/${gateWork.id}/artifacts/prose/save`, jsonPost({
        chapter: 1,
        expectedArtifactId: proseHead.id,
        expectedHeadVersion: proseHead.version,
        expectedHumanStatus: 'pending',
        content: { text: `草稿正文 ${i}` },
      }))
      proseHead = res.artifact
    })
  }
  metrics.saveProseCas = summarize(saveProseSamples)
  await timed([], () => requestJson(`${baseUrl}/api/works/${gateWork.id}/artifacts/prose/approve`, jsonPost({
    chapter: 1, expectedArtifactId: proseHead.id, expectedHeadVersion: proseHead.version, content: { text: '最终定稿正文' },
  })))

  const advanceSamples = []
  for (let i = 0; i < Math.min(options.iterations, 100); i += 1) {
    const work = await requestJson(`${baseUrl}/api/works`, jsonPost({ seed: `advance 基准 ${i}` }), 201)
    await timed(advanceSamples, () => requestJson(`${baseUrl}/api/works/${work.id}/advance`, jsonPost({})))
  }
  metrics.advanceDemo = summarize(advanceSamples)

  if (options.coldStarts > 0) {
    const cliSamples = []
    for (let i = 0; i < options.coldStarts; i += 1) {
      await timed(cliSamples, () => runOnce(cliBin, ['--help'], benchEnv(folder, { A4N_SERVE_WEB: '0' })))
    }
    metrics.cliHelpColdStart = summarize(cliSamples)

    const workerSamples = []
    const tsLoader = new URL(`file://${join(root, 'apps/server/node_modules/tsx/dist/loader.mjs')}`).href
    const venvPython = join(root, 'apps/server-py/.venv/bin/python')
    const useVenv = existsSync(venvPython)
    const workerCmd = options.impl === 'ts' || options.impl === 'ts-prod'
      ? [process.execPath, ['--import', tsLoader, join(root, 'apps/server/src/step-lab-main.ts')], root]
      : useVenv
        ? [venvPython, ['-m', 'agent4novel_server.runner'], join(root, 'apps/server-py')]
        : ['uv', ['run', '--directory', join(root, 'apps/server-py'), 'python', '-m', 'agent4novel_server.runner'], root]
    const payload = JSON.stringify({ stepId: 'caption', input: { seed: '冷启动探针' } })
    for (let i = 0; i < options.coldStarts; i += 1) {
      await timed(workerSamples, () => runOnce(workerCmd[0], workerCmd[1], benchEnv(folder, { A4N_SERVE_WEB: '0' }), payload, workerCmd[2]))
    }
    metrics.stepWorkerColdStart = summarize(workerSamples)
  }

  const report = {
    label: options.label,
    impl: options.impl,
    baseUrl,
    node: process.version,
    works: options.works,
    iterations: options.iterations,
    metrics,
  }
  console.log(`Benchmark [${options.label}] impl=${options.impl} works=${options.works} iterations=${options.iterations}`)
  for (const [name, summary] of Object.entries(metrics)) {
    console.log(`  ${name.padEnd(20)} p50=${String(summary.p50Ms).padStart(8)}ms  p95=${String(summary.p95Ms).padStart(8)}ms  p99=${String(summary.p99Ms).padStart(8)}ms  ops/s=${summary.opsPerSec}`)
  }
  if (options.out) await writeFile(options.out, `${JSON.stringify(report, null, 2)}\n`)
} finally {
  if (server) await server.stop()
  await rm(folder, { recursive: true, force: true })
}
