import { build } from 'esbuild'
import { cp, mkdir, readFile, rm, symlink, writeFile } from 'node:fs/promises'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'

const execFileAsync = promisify(execFile)

const serverRoot = new URL('../', import.meta.url)
const output = new URL('dist/', serverRoot)
const manifest = JSON.parse(await readFile(new URL('package.json', serverRoot), 'utf8'))
await rm(output, { recursive: true, force: true })
await mkdir(output, { recursive: true })
await build({
  entryPoints: [fileURLToPath(new URL('src/start.ts', serverRoot))],
  outfile: fileURLToPath(new URL('start.js', output)),
  bundle: true, platform: 'node', format: 'esm', target: 'node22.13',
  external: Object.keys(manifest.dependencies).filter(name => name !== '@agent4novel/contracts'),
})
// Bundled import.meta.url resolves beside start.js. Prompts remain files (ADR-0002).
await cp(new URL('src/steps/skills/', serverRoot), new URL('skills/', output), { recursive: true })

// Keep the public RPC declaration independent from the unpublished source tree.
// The package export points at this generated artifact; the root api.d.ts remains
// the workspace fallback used before a build has run.
await execFileAsync('pnpm', ['exec', 'tsc', '-p', 'tsconfig.api.json'], { cwd: fileURLToPath(serverRoot) })
const packageManifest = JSON.parse(await readFile(new URL('package.json', serverRoot), 'utf8'))
if (packageManifest.exports?.['./api']?.types !== './dist/api/api.d.ts') {
  throw new Error('server API declaration export drifted from the generated artifact')
}
const packCheck = JSON.parse((await execFileAsync('pnpm', ['pack', '--dry-run', '--json'], { cwd: fileURLToPath(serverRoot) })).stdout)
if (!packCheck.files.some(({ path }) => path === 'dist/api/api.d.ts')) {
  throw new Error('server API declaration is missing from the package tarball')
}
const consumer = await mkdtemp(join(tmpdir(), 'a4n-rpc-consumer-'))
try {
  await mkdir(join(consumer, 'node_modules', '@agent4novel'), { recursive: true })
  await symlink(fileURLToPath(serverRoot), join(consumer, 'node_modules', '@agent4novel', 'server'), 'dir')
  await writeFile(join(consumer, 'index.ts'), "import type { AppType } from '@agent4novel/server/api'\nconst routeType: AppType | undefined = undefined\nvoid routeType\n")
  await writeFile(join(consumer, 'tsconfig.json'), JSON.stringify({
    compilerOptions: { strict: true, module: 'NodeNext', moduleResolution: 'NodeNext', target: 'ES2022', skipLibCheck: true },
    files: ['index.ts'],
  }))
  await execFileAsync('pnpm', ['exec', 'tsc', '--noEmit', '-p', 'tsconfig.json'], { cwd: consumer })
} finally {
  await rm(consumer, { recursive: true, force: true })
}
