import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const pnpm = process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm'

const children = [
  spawn(pnpm, ['run', 'dev:server'], { cwd: root, stdio: 'inherit', env: process.env }),
  spawn(pnpm, ['run', 'dev:web'], { cwd: root, stdio: 'inherit', env: process.env }),
]

let stopping = false
function stop(code = 0) {
  if (stopping) return
  stopping = true
  for (const child of children) {
    if (child.exitCode === null && child.signalCode === null) child.kill('SIGTERM')
  }
  setTimeout(() => process.exit(code), 500).unref()
}

process.on('SIGINT', () => stop(0))
process.on('SIGTERM', () => stop(0))
for (const child of children) {
  child.on('exit', code => {
    if (!stopping) stop(code ?? 1)
  })
}
