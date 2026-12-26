// Checks the rules of docs/design-system.md that a text search can decide. Run by "npm run lint".
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const TOKEN_FILE = 'theme/tokens.css'
// Data, not styling: strip colors and the colors of the effect previews.
const COLOR_DATA = ['lib/palette.ts', 'lib/effectColors.ts', 'lib/effectPreview.ts', 'lib/color.ts']
const EXCEPTIONS = [
  // The filled part of a slider track: two flat colors with one hard edge.
  { file: 'theme/controls.css', rule: 'gradient', has: '--led-range-fill' },
]
const DASHES = [0x2013, 0x2014].map((code) => String.fromCodePoint(code))

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    return statSync(path).isDirectory() ? files(path) : [path]
  })
}

/** The lines of a file that hold CSS, as [line number, text]. A .vue file gives only its style blocks. */
function cssLines(path, text) {
  const lines = text.split(/\r?\n/).map((line, index) => [index + 1, line])
  if (!path.endsWith('.vue')) return lines
  let inside = false
  return lines.filter(([, line]) => {
    if (/^<style/.test(line)) inside = true
    else if (/^<\/style>/.test(line)) inside = false
    else return inside
    return false
  })
}

/** The template of a .vue file with its tags and interpolations blanked, as [line number, visible text, source]. */
function templateText(text) {
  const lines = text.split(/\r?\n/)
  const end = lines.lastIndexOf('</template>')
  const source = lines.slice(0, end < 0 ? 0 : end)
  let visible = ''
  let quote = ''
  let inTag = false
  let inCurly = false
  const template = source.join('\n')
  for (let i = 0; i < template.length; i++) {
    const char = template[i]
    if (char === '\n') visible += char
    else if (inTag) {
      // An attribute value can hold ">", as in an arrow function.
      if (quote) quote = char === quote ? '' : quote
      else if (char === '"' || char === "'") quote = char
      else if (char === '>') inTag = false
      visible += ' '
    } else if (inCurly) {
      if (template.startsWith('}}', i)) inCurly = false
      visible += ' '
    } else if (char === '<') {
      inTag = true
      visible += ' '
    } else if (template.startsWith('{{', i)) {
      inCurly = true
      visible += ' '
    } else visible += char === '}' ? ' ' : char
  }
  return visible.split('\n').map((line, index) => [index + 1, line, source[index]])
}

const CSS_RULES = [
  ['raw-color', /#[0-9a-f]{3,8}\b|\b(rgba?|hsla?|oklch|color-mix)\(/i, 'a color outside the token file'],
  ['raw-size', /(?<![\w-])(?!0(px)?\b)\d*\.?\d+(px|rem|em|ms|s)\b/, 'a size or duration outside the token file'],
  ['raw-weight', /font-weight:\s*\d/, 'a font weight outside the token file'],
  ['raw-opacity', /opacity:\s*[\d.]/, 'an opacity outside the token file'],
  ['uppercase', /text-transform:\s*uppercase|letter-spacing/, 'uppercase or letter-spaced text'],
  ['gradient', /gradient\(/, 'a gradient'],
  ['shadow', /(box|text)-shadow|drop-shadow\(|backdrop-filter|blur\(/, 'a shadow, glow or blur'],
]

export function lint(src) {
  const findings = []
  const report = (file, line, rule, what, text) => {
    if (EXCEPTIONS.some((e) => e.file === file && e.rule === rule && text.includes(e.has))) return
    findings.push(`${file}:${line} ${rule}: ${what}: ${text.trim().slice(0, 100)}`)
  }
  const all = files(src)
    .map((path) => [relative(src, path).replaceAll('\\', '/'), path])
    .filter(([file]) => /\.(vue|css|ts)$/.test(file) && !/\.spec\.ts$/.test(file) && !file.startsWith('mock/'))

  const texts = new Map(all.map(([file, path]) => [file, readFileSync(path, 'utf8')]))
  // A token that a component sets for itself at run time, such as the slider fill.
  const setAtRunTime = new Set([...texts.values()].flatMap((text) => [...text.matchAll(/'(--led-[\w-]+)'/g)].map((match) => match[1])))
  const tokenText = readFileSync(join(src, TOKEN_FILE), 'utf8')
  const defined = new Set([...tokenText.matchAll(/(--led-[\w-]+)\s*:/g)].map((match) => match[1]))
  const used = new Set([...tokenText.matchAll(/var\((--led-[\w-]+)/g)].map((match) => match[1]))

  for (const [file, text] of texts) {
    for (const match of text.matchAll(/var\((--led-[\w-]+)/g)) {
      used.add(match[1])
      if (!defined.has(match[1]) && !setAtRunTime.has(match[1])) {
        report(file, 0, 'unknown-token', 'this token is not defined', match[1])
      }
    }
    if (file !== TOKEN_FILE && /\.(vue|css)$/.test(file)) {
      for (const [line, css] of cssLines(file, text)) {
        if (/^\s*@media/.test(css) || /^\s*(\/\*|\*|\/\/)/.test(css)) continue
        for (const [rule, pattern, what] of CSS_RULES) if (pattern.test(css)) report(file, line, rule, what, css)
        if (css.includes('var(--led-focus)') && !/outline/.test(css)) {
          report(file, line, 'focus-color', 'the focus color is for the focus ring only', css)
        }
      }
    }
    if (file.endsWith('.vue')) {
      for (const [line, visible, html] of templateText(text)) {
        if (/[A-Za-z]{2,}/.test(visible)) {
          report(file, line, 'text-in-template', 'visible text belongs in strings.ts', html)
        }
        if (/\s(aria-label|title|placeholder|alt)="[^"]*[A-Za-z]/.test(html)) {
          report(file, line, 'text-in-template', 'visible text belongs in strings.ts', html)
        }
      }
    }
    if (!COLOR_DATA.includes(file) && /\.(vue|ts)$/.test(file)) {
      text.split(/\r?\n/).forEach((line, index) => {
        if (DASHES.some((dash) => line.includes(dash))) report(file, index + 1, 'dash', 'an em or en dash in the app', line)
      })
    }
  }
  for (const token of defined) if (!used.has(token)) report(TOKEN_FILE, 0, 'unused-token', 'nothing uses this token', token)
  return findings
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const src = process.argv[2] ?? join(fileURLToPath(new URL('.', import.meta.url)), '..', 'src')
  const findings = lint(src)
  for (const finding of findings) console.error(finding)
  if (findings.length) {
    console.error(`design-lint: ${findings.length} finding(s). The rules are in docs/design-system.md.`)
    process.exit(1)
  }
}
