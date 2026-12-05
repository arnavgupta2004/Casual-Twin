// Records authentic interaction takes of the LIVE deployed console (https://causal-twin.onrender.com).
//
//   node record.mjs <out_dir> [take ...]
//
// Each take: a fresh browser context (no cookies, no extensions, no personal profile), system Chrome
// in headless mode, 1600x900 CSS viewport at deviceScaleFactor 1.2 (= 1920x1080 pixels). Frames come
// from Chrome's DevTools screencast (JPEG q=95) with wall-clock timestamps; markers are logged for
// every beat so the edit can cut precisely. The only thing injected into the page is a visible
// cursor (a DOM element that follows real mouse events), because headless Chrome draws none.
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'

const APP = 'https://causal-twin.onrender.com'
const API = 'https://causaltwin-api-tpmw.onrender.com'
const OUT = process.argv[2]
const ONLY = process.argv.slice(3)

const CURSOR_JS = `
(() => {
  const install = () => {
    if (document.getElementById('__film_cursor')) return
    const c = document.createElement('div'); c.id = '__film_cursor'
    c.innerHTML = '<svg width="26" height="26" viewBox="0 0 26 26"><path d="M3 2 L3 21 L8.2 16.4 L11.6 24 L14.8 22.6 L11.5 15.2 L18.5 15.2 Z" fill="#fff" stroke="#0b0f14" stroke-width="1.6" stroke-linejoin="round"/></svg>'
    Object.assign(c.style, { position: 'fixed', left: '0px', top: '0px', zIndex: 2147483647, pointerEvents: 'none',
      transform: 'translate(-3px,-2px)', filter: 'drop-shadow(0 2px 3px rgba(0,0,0,.55))', display: 'none' })
    document.documentElement.appendChild(c)
    addEventListener('mousemove', (e) => { c.style.display = 'block'; c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px' }, true)
    addEventListener('mousedown', (e) => {
      const r = document.createElement('div')
      Object.assign(r.style, { position: 'fixed', left: (e.clientX - 18) + 'px', top: (e.clientY - 18) + 'px', width: '36px', height: '36px',
        borderRadius: '50%', border: '2px solid rgba(56,189,248,.9)', zIndex: 2147483646, pointerEvents: 'none',
        transition: 'transform .45s ease-out, opacity .45s ease-out', transform: 'scale(.35)', opacity: '1' })
      document.documentElement.appendChild(r)
      requestAnimationFrame(() => { r.style.transform = 'scale(1.25)'; r.style.opacity = '0' })
      setTimeout(() => r.remove(), 600)
    }, true)
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install()
})()`

async function take(name, fn) {
  if (ONLY.length && !ONLY.includes(name)) return
  const dir = path.join(OUT, name); fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true })
  const browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--hide-scrollbars', '--force-color-profile=srgb'] })
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1.2, colorScheme: 'dark' })
  await ctx.addInitScript(CURSOR_JS)
  const page = await ctx.newPage()
  const cdp = await ctx.newCDPSession(page)
  const frames = []; const markers = []; const boxes = []
  let n = 0
  cdp.on('Page.screencastFrame', async (f) => {
    const file = `f${String(n++).padStart(6, '0')}.jpg`
    fs.writeFileSync(path.join(dir, file), Buffer.from(f.data, 'base64'))
    frames.push({ file, t: f.metadata.timestamp })
    await cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {})
  })
  const mark = (label) => { markers.push({ label, t: Date.now() / 1000 }); console.log(`  [${name}] ${label}`) }
  // bounding box of an element in recorded-frame pixels (CSS px x deviceScaleFactor 1.2), at this moment
  const box = async (label, loc) => {
    const b = await loc.boundingBox({ timeout: 1500 }).catch(() => null)
    if (!b) { console.log(`  [${name}] box ${label}: NOT FOUND`); return }
    boxes.push({ label, t: Date.now() / 1000, x: b.x * 1.2, y: b.y * 1.2, w: b.width * 1.2, h: b.height * 1.2 })
  }
  let mx = 800, my = 450
  const sleep = (ms) => page.waitForTimeout(ms)
  const ease = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2)
  async function moveTo(x, y, ms = 900) {
    const x0 = mx, y0 = my, steps = Math.max(8, Math.round(ms / 16)), t0 = Date.now()
    // slight arc so the path looks hand-driven, not robotic
    const bend = Math.min(60, Math.hypot(x - x0, y - y0) * 0.08)
    for (let i = 1; i <= steps; i++) {
      const u = ease(i / steps), nx = x0 + (x - x0) * u - bend * Math.sin(Math.PI * u) * 0.4, ny = y0 + (y - y0) * u - bend * Math.sin(Math.PI * u)
      await page.mouse.move(nx, ny)
      const due = t0 + (ms * i) / steps - Date.now(); if (due > 0) await sleep(due)
    }
    mx = x; my = y
  }
  async function center(loc) { const b = await loc.boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2] }
  async function scrollTo(y, ms = 1400) {
    await page.evaluate(([target, dur]) => new Promise((res) => {
      const y0 = window.scrollY, max = document.documentElement.scrollHeight - innerHeight, y1 = Math.max(0, Math.min(max, target)), t0 = performance.now()
      const e = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2)
      const step = (now) => { const u = Math.min(1, (now - t0) / dur); window.scrollTo(0, y0 + (y1 - y0) * e(u)); u < 1 ? requestAnimationFrame(step) : res() }
      requestAnimationFrame(step)
    }), [y, ms])
  }
  const docTop = (loc) => loc.evaluate((e) => e.getBoundingClientRect().top + window.scrollY)
  async function reveal(loc, offset = 160, ms = 1200) {
    const b = await loc.boundingBox()
    if (b && b.y > 90 && b.y + b.height < 860) return
    await scrollTo((await docTop(loc)) - offset, ms)
  }
  async function click(loc, ms = 850) {
    await reveal(loc); const [x, y] = await center(loc); await moveTo(x, y, ms); await sleep(160)
    await page.mouse.down(); await sleep(70); await page.mouse.up(); await sleep(120)
  }
  async function type(loc, text) { await click(loc, 700); await loc.fill(''); await loc.pressSequentially(text, { delay: 85 }) }
  const h = { page, mark, box, sleep, moveTo, center, scrollTo, docTop, reveal, click, type }

  console.log(`take ${name}`)
  await page.goto(`${APP}/${fn.start ?? '#/overview'}`, { waitUntil: 'domcontentloaded', timeout: 120000 })
  await page.getByText('Evidence package loaded').waitFor({ timeout: 120000 })
  await page.getByText('API online').first().waitFor()
  await sleep(1200)
  await page.mouse.move(mx, my)
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 95, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 })
  await sleep(400); mark('start')
  await fn(h)
  mark('end'); await sleep(500)
  await cdp.send('Page.stopScreencast')
  await sleep(300)
  fs.writeFileSync(path.join(dir, 'manifest.json'), JSON.stringify({ name, url: APP, viewport: '1600x900@1.2', frames, markers, boxes }, null, 1))
  console.log(`  ${frames.length} frames, ${(frames.at(-1).t - frames[0].t).toFixed(1)} s`)
  await browser.close()
}

// warm-up: wake the free backend so no cold start appears on camera
const t0 = Date.now(); const r = await fetch(`${API}/health`).catch(() => null)
console.log(`backend warm-up: ${r?.status} in ${((Date.now() - t0) / 1000).toFixed(1)} s`)

// ---- TAKE 1: overview -> known scenario, cooling blockage -> result -> alternatives -> the wrong fix
const known = async ({ page, mark, box, sleep, moveTo, center, scrollTo, docTop, reveal, click }) => {
  await moveTo(560, 470, 1400); await sleep(2600); mark('overview_diagram')
  await moveTo(1180, 410, 1200); await sleep(1200)
  await click(page.getByRole('link', { name: 'Decision Console' })); await sleep(900); mark('console_open')
  await click(page.getByRole('radio', { name: 'Known scenario' })); await sleep(500)
  await click(page.getByRole('radio', { name: 'Cooling blockage' })); await sleep(900); mark('blockage_selected')
  await click(page.getByRole('button', { name: 'Run recommendation' })); mark('run_clicked')
  await page.getByText('Ranked alternatives').waitFor({ timeout: 60000 }); mark('result_arrived')
  await sleep(700); await scrollTo(210, 900); await sleep(400)
  await box('summary_badge', page.getByText('Conditional recommendation', { exact: false }).first())
  await box('summary_title', page.getByText('Clean heat exchanger', { exact: true }).first())
  await box('arr_value', page.getByText('+0.4216').first())
  await box('lb_value', page.getByText('+0.3851').first())
  await box('n_value', page.getByText('400', { exact: true }).first())
  await box('stage_value', page.getByText('confirmation', { exact: true }).first())
  await box('envelope_value', page.getByText('[+0.4033, +0.4403]').first())
  await box('reliability_badge', page.getByText('Reduced', { exact: true }).first())
  await box('interval_panel', page.getByText(/Absolute risk reduction \(probability units/i).first().locator('xpath=..'))
  await box('reliability_flags', page.getByText('Reliability flags:').first().locator('xpath=..'))
  const lbl = page.getByText('Decision lower bound', { exact: false }).first()
  const [lx, ly] = await center(lbl); await moveTo(lx + 40, ly + 30, 1100); mark('summary_numbers'); await sleep(3200)
  const iv = page.getByText(/Absolute risk reduction \(probability units/i).first()
  const [ix, iy] = await center(iv); await moveTo(ix + 380, iy + 40, 1000); mark('interval'); await sleep(2600)
  const flags = page.getByText('Reliability flags:').first(); const [fx, fy] = await center(flags); await moveTo(fx + 120, fy, 800); mark('reliability_flag'); await sleep(2400)
  const alt = page.getByText('Ranked alternatives', { exact: true }).first()
  await scrollTo((await docTop(alt)) - 110, 1700); mark('alternatives'); await sleep(600)
  await box('alt_table', page.locator('table').filter({ hasText: 'CLEAN_EXCHANGER' }).first())
  await box('row_clean', page.locator('tr').filter({ hasText: 'CLEAN_EXCHANGER' }).first())
  await box('row_coolant90', page.locator('tr').filter({ hasText: 'COOLANT_COMMAND_090' }).first())
  const r1 = page.locator('button[aria-expanded]').filter({ hasText: 'CLEAN_EXCHANGER' }).first()
  const [ax, ay] = await center(r1); await moveTo(ax, ay, 900); await sleep(2200)
  const r7 = page.locator('button[aria-expanded]').filter({ hasText: 'COOLANT_COMMAND_100' }).first()
  await scrollTo((await docTop(r7)) - 420, 1500); await sleep(300)
  const [cx, cy] = await center(r7); await moveTo(cx, cy, 1000); mark('coolant100_row'); await sleep(1400)
  await click(r7, 300); mark('coolant100_expanded'); await sleep(700)
  await scrollTo((await docTop(r7)) - 300, 900); await sleep(400)
  await box('row_coolant100', page.locator('tr').filter({ hasText: 'COOLANT_COMMAND_100' }).first())
  await box('row_coolant90_exp', page.locator('tr').filter({ hasText: 'COOLANT_COMMAND_090' }).first())
  await box('coolant100_detail', page.locator('tr').filter({ hasText: 'confirmation' }).filter({ hasText: '-0.2137' }).last())
  await sleep(2600)
  // risk comparison: switch the chart to the coolant action
  const sel = page.locator('select').first()
  await scrollTo((await docTop(sel)) - 140, 1700); await sleep(500)
  const [sx, sy] = await center(sel); await moveTo(sx, sy, 900); await sleep(300)
  await page.mouse.down(); await page.mouse.up(); await sleep(150); await page.keyboard.press('Escape').catch(() => {})
  await sel.selectOption({ label: 'Force coolant command to 100%' }); mark('chart_coolant100'); await sleep(900)
  await box('chart_panel', page.getByText('Synthetic-model failure-risk estimate').first().locator('xpath=ancestor::section[1]'))
  await box('chart_row', page.locator('tr').filter({ hasText: '0.6470' }).first())
  await box('chart_arr', page.getByText('-0.2137').first())
  const bars = page.getByText('With Force coolant command to 100%').first(); const [bx, by] = await center(bars)
  await moveTo(bx - 60, by - 170, 1100); await sleep(1600)
  const arr = page.getByText('-0.2137').first(); const [rx, ry] = await center(arr); await moveTo(rx - 10, ry + 4, 900); mark('chart_arr'); await sleep(2400)
  // model-reference warning for the coolant action
  const disc = page.getByText(/warnings? for other tested actions/).first()
  await reveal(disc, 360, 1500); await sleep(300)
  await click(disc); mark('warnings_open'); await sleep(600)
  const card = page.getByText('Force coolant command to 100% · Cooling blockage').first()
  await scrollTo((await docTop(card)) - 230, 1600); await sleep(300)
  const p = page.getByText('4.279 bar').first(); const [px, py] = await center(p); await moveTo(px + 40, py + 6, 1000); mark('pressure_warning')
  await box('pressure_value', p)
  await box('pressure_card', card.locator('xpath=..'))
  await sleep(3800)
  await moveTo(px + 120, py + 120, 900); await sleep(1500)
}
known.start = '#/overview'
await take('t1_known_blockage', known)

// ---- TAKE 2: robust maximin over blockage + pump, then operator-weighted 0.6 / 0.4, then normal operation
const scenarios = async ({ page, mark, box, sleep, moveTo, center, scrollTo, docTop, reveal, click, type }) => {
  await moveTo(420, 300, 900); await sleep(800)
  await click(page.getByRole('radio', { name: 'Robust (maximin)' })); mark('robust_mode'); await sleep(700)
  await click(page.getByLabel('Cooling blockage').first()); await sleep(350)
  await click(page.getByLabel('Pump degradation').first()); mark('robust_selected'); await sleep(800)
  await click(page.getByRole('button', { name: 'Run recommendation' })); mark('robust_run')
  await page.getByText('Ranked alternatives').waitFor({ timeout: 60000 }); await sleep(600); mark('robust_result')
  await scrollTo(210, 900)
  await sleep(500)
  await box('robust_lb', page.getByText('+0.0025').first())
  await box('robust_worst', page.getByText('Pump degradation', { exact: true }).last())
  const lb = page.getByText('Worst-case decision lower bound', { exact: false }).first(); const [lx, ly] = await center(lb).catch(() => [900, 400]); await moveTo(lx + 40, ly + 30, 1000); await sleep(3100)
  await scrollTo(0, 1300); await sleep(300)
  await click(page.getByRole('radio', { name: 'Probability-weighted' })); mark('weighted_mode'); await sleep(700)
  await click(page.getByLabel('Include Cooling blockage')); await sleep(300)
  await type(page.getByLabel('Probability of Cooling blockage in percent'), '60'); await sleep(300)
  await click(page.getByLabel('Include Pump degradation')); await sleep(300)
  await type(page.getByLabel('Probability of Pump degradation in percent'), '40'); mark('weighted_probs'); await sleep(300)
  await box('weighted_inputs', page.getByText('Scenario probabilities').first().locator('xpath=..'))
  await sleep(200)
  await type(page.locator('textarea').first(), 'Illustrative operator-supplied probabilities'); mark('weighted_source'); await sleep(600)
  await click(page.getByRole('button', { name: 'Run recommendation' })); mark('weighted_run')
  await page.waitForTimeout(400); await page.getByText('Ranked alternatives').waitFor({ timeout: 60000 }); await sleep(700); mark('weighted_result')
  await scrollTo(210, 900)
  await sleep(500)
  await box('weighted_lb', page.getByText('+0.2321').first())
  const lb2 = page.getByText('+0.2321').first(); const [x2, y2] = await center(lb2); await moveTo(x2 + 40, y2 + 30, 1000); await sleep(3100)
  await scrollTo(0, 1300); await sleep(300)
  await click(page.getByRole('radio', { name: 'Known scenario' })); await sleep(500)
  await click(page.getByRole('radio', { name: 'Normal operation' })); mark('normal_selected'); await sleep(600)
  await click(page.getByRole('button', { name: 'Run recommendation' })); mark('normal_run')
  await page.waitForTimeout(400); await page.getByText('Ranked alternatives').waitFor({ timeout: 60000 }); await sleep(700); mark('normal_result')
  await scrollTo(210, 900); await moveTo(900, 240, 900); await sleep(300)
  await box('normal_heading', page.getByText('No intervention', { exact: true }).first())
  await box('normal_badge', page.getByText(/no action supported/i).first())
  await sleep(3500)
}
scenarios.start = '#/console'
await take('t2_robust_weighted_normal', scenarios)

// ---- TAKE 3: synthetic telemetry page (the console's real /generate request)
const telemetry = async ({ page, mark, sleep, moveTo, scrollTo, click }) => {
  await moveTo(600, 300, 900); await sleep(600)
  const btn = page.getByRole('button', { name: /generate/i }).first()
  await click(btn); mark('telemetry_run')
  await page.waitForTimeout(2500); mark('telemetry_result'); await sleep(1500)
  await scrollTo(380, 2200); await sleep(2500); await scrollTo(760, 2200); await sleep(2500)
}
telemetry.start = '#/telemetry'
await take('t3_telemetry', telemetry)
