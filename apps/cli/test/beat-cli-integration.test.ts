import { spawn } from 'node:child_process'
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, it } from 'vitest'
import { beatArtifactSchema, beatCommandResponseSchema, diagnosticResponseSchema } from '@agent4novel/contracts'
import { startPythonServer } from './python-server.js'
import { cliBin } from './cli-process.js'

it('drives the independent Beat workflow through edited regeneration, approval and filtered diagnostics', async () => {
  const server = await startPythonServer()
  const port = server.port
  const folder = await mkdtemp(join(tmpdir(), 'a4n-beat-cli-'))
  try {
    const cli = (args: string[]) => new Promise<{ status: number | null; stdout: string; stderr: string }>((resolve, reject) => {
      const child = spawn(cliBin, [...args, '--url', `http://127.0.0.1:${port}`])
      let stdout = ''; let stderr = ''
      child.stdout.on('data', chunk => { stdout += String(chunk) }); child.stderr.on('data', chunk => { stderr += String(chunk) })
      child.once('error', reject); child.once('close', status => resolve({ status, stdout, stderr }))
    })
    const created = JSON.parse((await cli(['create', '--seed', '合成素材：以日常对话建立关系。'])).stdout)
    for (const args of [['advance', created.id], ['select', created.id], ['advance', created.id], ['approve', created.id, 'outline'], ['advance', created.id]]) expect((await cli(args)).status).toBe(0)
    const setting = JSON.parse((await cli(['get', created.id, '--kind', 'setting'])).stdout)
    const file = join(folder, 'request.json')
    await writeFile(file, JSON.stringify({ content: setting.content, expectedHeadVersion: setting.version }))
    expect((await cli(['approve-setting', created.id, '--file', file])).status).toBe(0)
    expect((await cli(['advance', created.id])).status).toBe(0)
    const old = beatArtifactSchema.parse(JSON.parse((await cli(['get', created.id, '--kind', 'beat', '--chapter', '1'])).stdout))
    const regeneration = { chapter: 1, expectedArtifactId: old.id, expectedHeadVersion: old.version, content: { ...old.content, goal: '作者改为温和问答' }, instructions: '围绕对话，不安排追逐。' }
    await writeFile(file, JSON.stringify(regeneration))
    const originalFile = await readFile(file, 'utf8')
    const result = await cli(['regenerate-beat', created.id, '--file', file])
    expect(result.status, result.stderr).toBe(0)
    const regenerated = beatCommandResponseSchema.parse(JSON.parse(result.stdout))
    expect(regenerated.artifact).toMatchObject({ version: 2, humanStatus: 'pending' })
    expect(regenerated.artifact.content.goal).toContain('作者改为温和问答')
    expect(await readFile(file, 'utf8')).toBe(originalFile)
    const stale = await cli(['regenerate-beat', created.id, '--file', file])
    expect(stale.status).toBe(1); expect(stale.stdout).toBe(''); expect(JSON.parse(stale.stderr).code).toBe('version-conflict')
    await writeFile(file, JSON.stringify({ chapter: 1, expectedArtifactId: regenerated.artifact.id, expectedHeadVersion: 2, content: { ...regenerated.artifact.content, ending: '作者选择在安静的门口结束。' } }))
    const approved = await cli(['approve-beat', created.id, '--file', file])
    expect(approved.status, approved.stderr).toBe(0)
    expect(beatCommandResponseSchema.parse(JSON.parse(approved.stdout)).artifact).toMatchObject({ id: regenerated.artifact.id, version: 2, humanStatus: 'approved', content: { ending: '作者选择在安静的门口结束。' } })
    const final = JSON.parse((await cli(['get', created.id])).stdout)
    expect(final.workflowState).toBe('ready-to-generate')
    expect(final.nextStepId).toBe('prose')
    expect(final.artifacts.some((a: { kind: string }) => a.kind === 'prose')).toBe(false)
    const logs = await cli(['logs', created.id, '--request-id', regenerated.command.requestId])
    expect(logs.status, logs.stderr).toBe(0)
    expect(diagnosticResponseSchema.parse(JSON.parse(logs.stdout)).commands).toHaveLength(1)
  } finally {
    await server.stop()
    await rm(folder, { recursive: true, force: true })
  }
}, 30_000)
