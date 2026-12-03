import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { performance } from 'node:perf_hooks'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))

function parseArgs(argv) {
  const options = { url: '', works: 20, iterations: 200, out: '', label: 'baseline' }
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i]
    if (arg === '--help' || arg === '-h') {
      console.log('Usage: node scripts/bench-baseline.mjs [--url <baseUrl>] [--works N] [--iterations N] [--label NAME] [--out FILE]')
      process.exit(0)
    }
    if (arg === '--url') options.url = argv[++i]
    else if (arg === '--works') options.works = Number(argv[++i])
    else if (arg === '--iterations') options.iterations = Number(argv[++i])
    else if (arg === '--label') options.label = argv[++i]
    else if (arg === '--out') options.out = argv[++i]
    else throw new Error(`unknown argument: ${arg}`)
  }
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

async function startTsServer(folder) {
  const env = {
    ...process.env,
    A4N_DATA_DIR: join(folder, 'data'),
    A4N_HOST: '127.0.0.1',
    A4N_PORT: '0',
    A4N_SEED_DEMO: '0',
    A4N_SERVE_WEB: '0',
    A4N_MODEL: '',
    LONGCAT_API_KEY: '',
    DEEPSEEK_API_KEY: '',
    KIMI_API_KEY: '',
    MOONSHOT_API_KEY: '',
  }
  const child = spawn('uv', ['run', '--directory', join(root, 'apps/server-py'), 'python', '-m', 'agent4novel_server.main'], {
    cwd: root,
    env,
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

const options = parseArgs(process.argv.slice(2))
const folder = await mkdtemp(join(tmpdir(), 'a4n-bench-'))
let server
try {
  const baseUrl = options.url || (server = await startTsServer(folder)).url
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

  const advanceSamples = []
  for (let i = 0; i < Math.min(options.iterations, 100); i += 1) {
    const work = await requestJson(`${baseUrl}/api/works`, jsonPost({ seed: `advance 基准 ${i}` }), 201)
    await timed(advanceSamples, () => requestJson(`${baseUrl}/api/works/${work.id}/advance`, jsonPost({})))
  }
  metrics.advanceDemo = summarize(advanceSamples)

  const report = {
    label: options.label,
    baseUrl,
    node: process.version,
    works: options.works,
    iterations: options.iterations,
    metrics,
  }
  console.log(`Benchmark [${options.label}] works=${options.works} iterations=${options.iterations}`)
  for (const [name, summary] of Object.entries(metrics)) {
    console.log(`  ${name.padEnd(16)} p50=${String(summary.p50Ms).padStart(7)}ms  p95=${String(summary.p95Ms).padStart(7)}ms  p99=${String(summary.p99Ms).padStart(7)}ms  ops/s=${summary.opsPerSec}`)
  }
  if (options.out) await writeFile(options.out, `${JSON.stringify(report, null, 2)}\n`)
} finally {
  if (server) await server.stop()
  await rm(folder, { recursive: true, force: true })
}
