// Renders the film's picture from the engine, frame by frame, in parallel workers.
//   node render.mjs <out_dir> [--frames a:b] [--workers N] [--stills t1,t2,...]
// Each worker renders a contiguous range into its own H.264 segment; segments are concatenated later.
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const SRC = path.resolve(HERE, '..')
const OUT = path.resolve(process.argv[2])
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d }
fs.mkdirSync(OUT, { recursive: true })
const TL = fs.readFileSync(path.join(SRC, 'data/timeline.json'), 'utf8')
const MT = fs.readFileSync(path.join(SRC, 'data/model_trajectories.json'), 'utf8')
const ART = fs.readFileSync(path.join(SRC, 'data/artifacts.json'), 'utf8')
const tl = JSON.parse(TL)
const browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--allow-file-access-from-files', '--force-color-profile=srgb', '--disable-gpu-vsync'] })
async function openEngine() {
  const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 })
  await ctx.addInitScript(`window.__TL=${TL};window.__MT=${MT};window.__ART=${ART};`)
  const page = await ctx.newPage()
  page.on('pageerror', (e) => console.error('PAGE ERROR', e.message))
  page.on('console', (m) => { if (m.type() === 'error') console.error('console', m.text()) })
  await page.goto('file://' + path.join(SRC, 'engine/index.html'))
  await page.waitForFunction(() => window.engineReady === true)
  return page
}
const stills = arg('--stills')
if (stills) {
  const page = await openEngine()
  for (const s of stills.split(',')) {
    const t = Number(s), i = Math.round(t * tl.fps)
    await page.evaluate((k) => window.renderFrame(k), i)
    await page.screenshot({ path: path.join(OUT, `still_${t.toFixed(2).padStart(7, '0')}.jpg`), type: 'jpeg', quality: 88 })
  }
  fs.writeFileSync(path.join(OUT, 'cues.json'), JSON.stringify(await page.evaluate(() => window.getCues()), null, 1))
  await browser.close(); process.exit(0)
}
const [a, b] = (arg('--frames') ?? `0:${tl.frames}`).split(':').map(Number)
const N = Number(arg('--workers', 6))
const page0 = await openEngine()
fs.writeFileSync(path.join(OUT, 'cues.json'), JSON.stringify(await page0.evaluate(() => window.getCues()), null, 1))
await page0.close()
const per = Math.ceil((b - a) / N), t0 = Date.now()
let done = 0
await Promise.all(Array.from({ length: N }, async (_, w) => {
  const s = a + w * per, e = Math.min(b, s + per)
  if (s >= e) return
  const page = await openEngine()
  const seg = path.join(OUT, `seg_${String(s).padStart(6, '0')}.mp4`)
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(tl.fps), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', '-r', String(tl.fps), seg], { stdio: ['pipe', 'inherit', 'inherit'] })
  for (let i = s; i < e; i++) {
    await page.evaluate((k) => window.renderFrame(k), i)
    const buf = await page.screenshot({ type: 'jpeg', quality: 96 })
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r))
    if (++done % 300 === 0) console.log(`${done}/${b - a} frames, ${((Date.now() - t0) / 1000).toFixed(0)} s`)
  }
  ff.stdin.end(); await new Promise((r) => ff.on('close', r))
}))
fs.writeFileSync(path.join(OUT, 'segments.txt'), fs.readdirSync(OUT).filter((f) => f.startsWith('seg_')).sort().map((f) => `file '${path.join(OUT, f)}'`).join('\n'))
console.log(`rendered ${b - a} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s`)
await browser.close()
