import { spawn, type ChildProcess } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { cliTestEnv } from './cli-process.js'

const serverPyDir = fileURLToPath(new URL('../../server-py', import.meta.url))

export async function startPythonServer(overrides: NodeJS.ProcessEnv = {}): Promise<{ port: number; url: string; dataDir: string; stop: () => Promise<void> }> {
  const dataDir = mkdtempSync(join(tmpdir(), 'a4n-py-cli-server-'))
  const child: ChildProcess = spawn(
    'uv',
    ['run', '--directory', serverPyDir, 'python', '-m', 'agent4novel_server.main'],
    {
      env: cliTestEnv({ A4N_DATA_DIR: dataDir, A4N_HOST: '127.0.0.1', A4N_PORT: '0', A4N_SERVE_WEB: '0', ...overrides }),
      stdio: ['ignore', 'pipe', 'pipe'],
    },
  )
  let output = ''
  let stderr = ''
  child.stderr?.on('data', chunk => { stderr += String(chunk) })
  try {
    const port = await new Promise<number>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`python server startup deadline: ${stderr}`)), 20_000)
      child.once('error', error => { clearTimeout(timer); reject(error) })
      child.once('exit', code => { clearTimeout(timer); reject(new Error(`python server exited (${code}): ${stderr}`)) })
      child.stdout?.on('data', chunk => {
        output += String(chunk)
        const match = /server listening on http:\/\/127\.0\.0\.1:(\d+)/.exec(output)
        if (match) { clearTimeout(timer); resolve(Number(match[1])) }
      })
    })
    const stop = () => new Promise<void>(resolve => {
      if (child.exitCode !== null || child.signalCode !== null) { rmSync(dataDir, { recursive: true, force: true }); resolve(); return }
      const timer = setTimeout(() => child.kill('SIGKILL'), 8_000)
      child.once('close', () => { clearTimeout(timer); rmSync(dataDir, { recursive: true, force: true }); resolve() })
      child.kill('SIGTERM')
    })
    return { port, url: `http://127.0.0.1:${port}`, dataDir, stop }
  } catch (error) {
    child.kill('SIGKILL')
    rmSync(dataDir, { recursive: true, force: true })
    throw error
  }
}
