import { describe, expect, it } from 'vitest'
import { cpSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
// @ts-expect-error a plain script without types
import { lint } from './design-lint.mjs'

const dir = (name: string) => fileURLToPath(new URL(name, import.meta.url))

describe('design-lint', () => {
  it('finds each kind of violation in the bad fixture', () => {
    const findings: string[] = lint(dir('./design-lint.fixture'))
    const rules = new Set(findings.map((finding) => finding.split(' ')[1].replace(':', '')))
    expect([...rules].sort()).toEqual(
      [
        'focus-color',
        'gradient',
        'raw-color',
        'raw-opacity',
        'raw-size',
        'raw-weight',
        'shadow',
        'text-in-template',
        'unknown-token',
        'unused-token',
        'uppercase',
      ].sort(),
    )
    expect(findings.filter((finding) => finding.includes('text-in-template'))).toHaveLength(2)
  })

  it('finds a dash that no source file may hold, so the test writes it', () => {
    const copy = mkdtempSync(join(tmpdir(), 'design-lint-'))
    try {
      cpSync(dir('./design-lint.fixture'), copy, { recursive: true })
      writeFileSync(join(copy, 'dash.ts'), `export const text = 'one ${String.fromCodePoint(0x2014)} two'\n`)
      expect(lint(copy).filter((finding: string) => finding.includes(' dash: '))).toHaveLength(1)
    } finally {
      rmSync(copy, { recursive: true, force: true })
    }
  })

  it('finds nothing in the app', () => {
    expect(lint(dir('../src'))).toEqual([])
  })
})
