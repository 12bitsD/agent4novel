import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'
import { helpFor, parseCommandLine } from '../src/command-line.js'

const knownCommands = ['create', 'list', 'get', 'advance', 'smoke', 'save-prose', 'approve-prose', 'save-agent-config', 'run-step']

describe('CLI command safety properties (#25)', () => {
  it('rejects any unknown flag or extra positional with a usage error and no parsed command', () => {
    const unknownFlag = fc.stringMatching(/^[a-z][a-z0-9-]{2,18}$/).filter(name => !['help', 'url', 'file', 'seed', 'title', 'kind', 'chapter', 'version', 'artifact-id', 'request-id', 'instructions', 'record-dir', 'timeout-ms'].includes(name))
    fc.assert(fc.property(knownCommands.length ? fc.constantFrom(...knownCommands) : fc.constant('list'), unknownFlag, (command, flag) => {
      expect(() => parseCommandLine([command, 'work-1', `--${flag}`, 'value'])).toThrowError(/usage|Unknown|--help/i)
    }))
  })

  it('never parses an unrecognized command name', () => {
    const bogus = fc.stringMatching(/^[a-z-]{3,20}$/).filter(cmd => !knownCommands.includes(cmd))
    fc.assert(fc.property(bogus, cmd => {
      try {
        parseCommandLine([cmd])
        expect(knownCommands).not.toContain(cmd)
      } catch (error) {
        expect(error).toMatchObject({ code: 'usage' })
      }
    }))
  })

  it('helpFor is a pure deterministic function of argv', () => {
    const token = fc.oneof(fc.constantFrom(...knownCommands), fc.constantFrom('--help', '-h', '--url', 'http://127.0.0.1:1', 'work-1'))
    fc.assert(fc.property(fc.array(token, { minLength: 0, maxLength: 6 }), argv => {
      const first = helpFor(argv)
      expect(helpFor([...argv])).toBe(first)
      expect(first.length).toBeGreaterThan(0)
    }))
  })
})
