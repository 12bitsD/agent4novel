import { spawn } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const serverPyDir = fileURLToPath(new URL('../apps/server-py', import.meta.url))

export function sanitizedEnv(overrides = {}) {
  return {
    PATH: process.env.PATH,
    TMPDIR: process.env.TMPDIR,
    HOME: process.env.HOME,
    A4N_MODEL: '',
    DEEPSEEK_API_KEY: '',
    LONGCAT_API_KEY: '',
    KIMI_API_KEY: '',
    MOONSHOT_API_KEY: '',
    A4N_LLM_TIMEOUT_MS: '1000',
    ...overrides,
  }
}

export async function startPythonServer(overrides = {}) {
  const dataDir = mkdtempSync(join(tmpdir(), 'a4n-py-prop-server-'))
  const child = spawn('uv', ['run', '--directory', serverPyDir, 'python', '-m', 'agent4novel_server.main'], {
    env: sanitizedEnv({ A4N_DATA_DIR: dataDir, A4N_HOST: '127.0.0.1', A4N_PORT: '0', A4N_SERVE_WEB: '0', ...overrides }),
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let output = ''
  let stderr = ''
  child.stderr.on('data', chunk => { stderr += String(chunk) })
  const cleanup = () => rmSync(dataDir, { recursive: true, force: true })
  try {
    const url = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`python server startup deadline: ${stderr}`)), 20_000)
      child.once('error', error => { clearTimeout(timer); reject(error) })
      child.once('exit', code => { clearTimeout(timer); reject(new Error(`python server exited (${code}): ${stderr}`)) })
      child.stdout.on('data', chunk => {
        output += String(chunk)
        const match = /server listening on http:\/\/127\.0\.0\.1:(\d+)/.exec(output)
        if (match) { clearTimeout(timer); resolve(`http://127.0.0.1:${Number(match[1])}`) }
      })
    })
    const stop = () => new Promise(resolve => {
      if (child.exitCode !== null || child.signalCode !== null) { cleanup(); resolve(); return }
      const timer = setTimeout(() => child.kill('SIGKILL'), 8_000)
      child.once('close', () => { clearTimeout(timer); cleanup(); resolve() })
      child.kill('SIGTERM')
    })
    return { url, dataDir, stop }
  } catch (error) {
    child.kill('SIGKILL')
    cleanup()
    throw error
  }
}
