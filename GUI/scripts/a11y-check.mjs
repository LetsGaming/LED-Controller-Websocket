// Loads every screen of the built web app in a real browser and measures what a text search cannot decide.
// Needs a build (npm run build) and Python with the server requirements. Exits 1 on any finding.
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const ROOT = fileURLToPath(new URL('../..', import.meta.url))
const PYTHON = process.env.PYTHON ?? 'python'
// An installed browser, such as "msedge". Empty takes the one that "npx playwright install chromium" brings.
const CHANNEL = process.env.A11Y_CHANNEL || undefined
const VIEWPORTS = [[360, 740], [768, 1024], [1280, 800], [800, 560]]
const SCREENS = ['/', '/strip/sim-living', '/strip/sim-desk', '/strip/sim-shelf', '/all']
const MIN_TARGET = 44

function startServer() {
  const server = spawn(PYTHON, ['tests/sim/strips.py', '0'], { cwd: ROOT, stdio: ['ignore', 'pipe', 'inherit'] })
  const origin = new Promise((resolve, reject) => {
    server.stdout.on('data', (data) => {
      const port = /ready on port (\d+)/.exec(String(data))?.[1]
      if (port) resolve(`http://localhost:${port}`)
    })
    server.on('exit', (code) => reject(new Error(`the server ended with code ${code}`)))
  })
  return { server, origin }
}

/** Runs in the page. */
function measure(minTarget) {
  const all = []
  const walk = (root) => {
    for (const element of root.querySelectorAll('*')) {
      all.push(element)
      if (element.shadowRoot) walk(element.shadowRoot)
    }
  }
  walk(document)
  const visible = (element) => {
    const box = element.getBoundingClientRect()
    const style = getComputedStyle(element)
    return box.width > 1 && box.height > 1 && style.visibility !== 'hidden' && !element.closest('.ion-page-hidden')
  }
  const parent = (element) => element.parentElement ?? element.getRootNode().host ?? null
  const rgba = (value) => value.match(/[\d.]+/g)?.map(Number)
  const light = (channels) => {
    const [r, g, b] = channels.map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const background = (element) => {
    for (let e = element; e; e = parent(e)) {
      const color = rgba(getComputedStyle(e).backgroundColor)
      if (color && (color[3] ?? 1) > 0.99) return color.slice(0, 3)
    }
    return [255, 255, 255]
  }
  const name = (element) => `${element.tagName.toLowerCase()} "${(element.getAttribute('aria-label') ?? element.textContent).trim().slice(0, 30)}"`
  const findings = []
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth) findings.push('the page overflows sideways')
  for (const element of all.filter(visible)) {
    if (element.matches('button, a[href], input, select, textarea')) {
      const box = element.getBoundingClientRect()
      if (box.width < minTarget || box.height < minTarget) {
        findings.push(`target under ${minTarget}px: ${name(element)} ${Math.round(box.width)}x${Math.round(box.height)}`)
      }
    }
    const text = [...element.childNodes].some((node) => node.nodeType === 3 && node.textContent.trim())
    if (!text || element.closest('[aria-hidden="true"], :disabled')) continue
    const style = getComputedStyle(element)
    const color = rgba(style.color)
    const [a, b] = [light(color.slice(0, 3)), light(background(element))]
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
    const size = parseFloat(style.fontSize)
    const needed = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5
    if (ratio < needed) findings.push(`contrast ${ratio.toFixed(2)} under ${needed}: ${name(element)}`)
    if (size < 13) findings.push(`text under 13px: ${name(element)}`)
  }
  const headings = all.filter((element) => element.tagName === 'H1' && visible(element))
  if (headings.length !== 1) findings.push(`${headings.length} h1 headings`)
  if (!document.title.endsWith('LED Controller')) findings.push(`title does not name the app: "${document.title}"`)
  return findings
}

/** Checks that need a sequence of actions. */
async function behaviour(page, origin) {
  const findings = []
  await page.setViewportSize({ width: 360, height: 740 })
  await page.goto(`${origin}/#/`)
  await page.getByRole('button', { name: /Living room/ }).first().press('Enter')
  await page.waitForTimeout(800)
  const focused = await page.evaluate(() => document.activeElement?.tagName)
  if (focused !== 'H1') findings.push(`after a navigation the focus is on ${focused}, not on the heading`)
  await page.keyboard.press('Tab')
  const ring = await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle)
  if (ring === 'none') findings.push('the focused control has no visible ring')

  const top = async (locator) => (await locator.boundingBox()).y
  const brightness = page.getByRole('slider', { name: 'Brightness' })
  const schedule = page.getByRole('button', { expanded: false }).filter({ hasText: /Turns|Off|No times/ })
  const swatch = page.getByRole('button', { name: 'Warm white' })
  if (!((await top(brightness)) < (await top(schedule.first())))) findings.push('the schedule is not below the brightness')
  if ((await top(swatch.first())) > 740) findings.push('the first colors are not on the first screen of a phone')

  // A focused effect tile must not end up under the sticky block above the list.
  await page.getByRole('button', { name: 'Effects' }).click()
  await page.waitForTimeout(500)
  await page.evaluate(() => window.scrollTo(0, 0))
  const tiles = page.locator('button.effect')
  await tiles.last().focus()
  await tiles.first().focus()
  await page.waitForTimeout(300)
  const hidden = await page.evaluate(() => {
    const tile = document.activeElement.getBoundingClientRect()
    const sticky = document.querySelector('.effects .top').getBoundingClientRect()
    return tile.top < sticky.bottom - 1 && sticky.bottom > 0 && tile.bottom > sticky.top
  })
  if (hidden) findings.push('a focused effect tile is under the sticky block')

  await page.route('**/led/**', (route) => route.abort())
  await page.goto('about:blank')
  await page.goto(`${origin}/#/`)
  await page.getByText('Cannot reach the server').waitFor({ timeout: 15000 }).catch(() => findings.push('no message for a server that is down'))
  findings.push(...(await page.evaluate(measure, MIN_TARGET)).map((finding) => `server down: ${finding}`))
  return findings
}

async function main() {
  if (!existsSync(`${ROOT}/GUI/dist/index.html`)) throw new Error('build the web app first: npm run build')
  const { server, origin: ready } = startServer()
  const findings = []
  let browser
  try {
    const origin = await ready
    browser = await chromium.launch({ channel: CHANNEL })
    for (const scheme of ['light', 'dark']) {
      const page = await browser.newPage({ colorScheme: scheme, reducedMotion: 'reduce' })
      // The build can hold any server address: the API calls go to the simulated server.
      await page.route('**/led/**', async (route) => {
        const { pathname, search } = new URL(route.request().url())
        await route.fulfill({ response: await route.fetch({ url: `${origin}${pathname}${search}` }) })
      })
      for (const [width, height] of VIEWPORTS) {
        await page.setViewportSize({ width, height })
        for (const screen of SCREENS) {
          await page.goto('about:blank')
          await page.goto(`${origin}/#${screen}`)
          await page.locator('h1').first().waitFor()
          await page.waitForTimeout(500)
          const found = await page.evaluate(measure, MIN_TARGET)
          findings.push(...found.map((finding) => `${scheme} ${width}x${height} ${screen}: ${finding}`))
        }
      }
      await page.close()
    }
    const page = await browser.newPage()
    await page.route('**/led/**', async (route) => {
      const { pathname, search } = new URL(route.request().url())
      await route.fulfill({ response: await route.fetch({ url: `${origin}${pathname}${search}` }) })
    })
    findings.push(...(await behaviour(page, origin)))
  } finally {
    await browser?.close()
    server.kill()
  }
  for (const finding of findings) console.error(finding)
  if (findings.length) {
    console.error(`a11y-check: ${findings.length} finding(s). The rules are in docs/design-system.md.`)
    process.exit(1)
  }
  console.log(`a11y-check: ${SCREENS.length} screens, ${VIEWPORTS.length} viewports, 2 themes, no finding`)
}

await main()
