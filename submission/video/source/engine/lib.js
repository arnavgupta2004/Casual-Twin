// CausalTwin film engine — shared drawing library.
// Every frame is a pure function of time: renderFrame(i) draws frame i (30 fps) onto a 1920x1080 canvas.
'use strict'
const W = 1920, H = 1080, FPS = 30
const C = {
  bg: '#05070a', bg2: '#0a0e14', text: '#e8edf3', soft: '#c3ccd6', muted: '#8a97a6', faint: '#5a6572', line: 'rgba(148,163,184,0.16)',
  grid: 'rgba(148,163,184,0.045)', panel: 'rgba(13,18,25,0.86)', cyan: '#38bdf8', cyanSoft: 'rgba(56,189,248,0.22)', ice: '#a5e3ff',
  amber: '#f5b942', amberSoft: 'rgba(245,185,66,0.18)', red: '#f05252', redSoft: 'rgba(240,82,82,0.18)', green: '#34d399', greenSoft: 'rgba(52,211,153,0.16)',
}
const SANS = '"SF Pro Display", "SF Pro Text", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif'
const MONO = '"SF Mono", Menlo, ui-monospace, monospace'

const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x))
const lerp = (a, b, u) => a + (b - a) * u
const prog = (t, a, b) => clamp((t - a) / (b - a))
const eio = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2)
const eout = (u) => 1 - Math.pow(1 - u, 3)
const eoutx = (u) => (u >= 1 ? 1 : 1 - Math.pow(2, -10 * u))
const ein = (u) => u * u * u
// fade in over [a, a+d], fade out over [b-d2, b]
const env = (t, a, d = 0.5, b = Infinity, d2 = 0.4) => Math.min(eout(prog(t, a, a + d)), Number.isFinite(b) ? 1 - eio(prog(t, b - d2, b)) : 1)

function rr(ctx, x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2)
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath()
}
function panel(ctx, x, y, w, h, o = {}) {
  ctx.save(); ctx.globalAlpha *= o.alpha ?? 1
  if (o.shadow !== false) { ctx.shadowColor = 'rgba(0,0,0,0.55)'; ctx.shadowBlur = o.blur ?? 40; ctx.shadowOffsetY = 10 }
  rr(ctx, x, y, w, h, o.r ?? 16); ctx.fillStyle = o.fill ?? C.panel; ctx.fill()
  ctx.shadowColor = 'transparent'
  ctx.lineWidth = o.lw ?? 1; ctx.strokeStyle = o.stroke ?? C.line; ctx.stroke()
  if (o.accent) { ctx.save(); rr(ctx, x, y, w, h, o.r ?? 16); ctx.clip(); ctx.fillStyle = o.accent; ctx.fillRect(x, y, 3, h); ctx.restore() }
  ctx.restore()
}
function text(ctx, s, x, y, o = {}) {
  ctx.save()
  ctx.globalAlpha *= o.alpha ?? 1
  ctx.font = `${o.weight ?? 400} ${o.size ?? 28}px ${o.mono ? MONO : SANS}`
  ctx.letterSpacing = `${o.track ?? 0}px`
  ctx.fillStyle = o.color ?? C.text
  ctx.textAlign = o.align ?? 'left'; ctx.textBaseline = o.base ?? 'alphabetic'
  if (o.glow) { ctx.shadowColor = o.glow; ctx.shadowBlur = o.glowBlur ?? 24 }
  ctx.fillText(s, x, y)
  const m = ctx.measureText(s).width
  ctx.restore()
  return m
}
function measure(ctx, s, o = {}) {
  ctx.save(); ctx.font = `${o.weight ?? 400} ${o.size ?? 28}px ${o.mono ? MONO : SANS}`; ctx.letterSpacing = `${o.track ?? 0}px`
  const m = ctx.measureText(s).width; ctx.restore(); return m
}
// typewriter-ish reveal of a label (characters appear over [a, a+d])
function typeText(ctx, s, x, y, t, a, d, o = {}) {
  const n = Math.floor(s.length * clamp((t - a) / d))
  if (n <= 0) return
  text(ctx, s.slice(0, n), x, y, o)
}
function pill(ctx, s, x, y, o = {}) {
  const size = o.size ?? 16, padX = o.padX ?? 14, h = o.h ?? size + 16
  const w = measure(ctx, s, { size, weight: o.weight ?? 600, track: o.track ?? 1.6, mono: o.mono }) + padX * 2 + (o.dot ? 18 : 0)
  const x0 = o.align === 'right' ? x - w : o.align === 'center' ? x - w / 2 : x
  ctx.save(); ctx.globalAlpha *= o.alpha ?? 1
  rr(ctx, x0, y, w, h, o.r ?? h / 2); ctx.fillStyle = o.fill ?? 'rgba(56,189,248,0.10)'; ctx.fill()
  ctx.lineWidth = 1.2; ctx.strokeStyle = o.stroke ?? 'rgba(56,189,248,0.55)'; ctx.stroke()
  if (o.dot) { ctx.beginPath(); ctx.arc(x0 + padX + 4, y + h / 2, 4, 0, 7); ctx.fillStyle = o.color ?? C.cyan; ctx.fill() }
  text(ctx, s, x0 + padX + (o.dot ? 18 : 0), y + h / 2 + 1, { size, weight: o.weight ?? 600, track: o.track ?? 1.6, color: o.color ?? C.cyan, base: 'middle', mono: o.mono })
  ctx.restore()
  return w
}
function arrow(ctx, x1, y1, x2, y2, o = {}) {
  const a = Math.atan2(y2 - y1, x2 - x1), hs = o.head ?? 12
  ctx.save(); ctx.globalAlpha *= o.alpha ?? 1
  ctx.strokeStyle = o.color ?? C.cyan; ctx.fillStyle = o.color ?? C.cyan; ctx.lineWidth = o.lw ?? 2
  if (o.dash) ctx.setLineDash(o.dash)
  ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2 - Math.cos(a) * hs * 0.6, y2 - Math.sin(a) * hs * 0.6); ctx.stroke()
  ctx.setLineDash([])
  if (o.headOn !== false) {
    ctx.beginPath(); ctx.moveTo(x2, y2); ctx.lineTo(x2 - hs * Math.cos(a - 0.42), y2 - hs * Math.sin(a - 0.42))
    ctx.lineTo(x2 - hs * Math.cos(a + 0.42), y2 - hs * Math.sin(a + 0.42)); ctx.closePath(); ctx.fill()
  }
  ctx.restore()
}
// partial polyline (u in 0..1 of total length)
function polyline(ctx, pts, u = 1) {
  let L = 0; const seg = []
  for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push(d); L += d }
  let rem = L * clamp(u)
  ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1])
  for (let i = 1; i < pts.length && rem > 0; i++) {
    const d = seg[i - 1], f = Math.min(1, rem / d)
    ctx.lineTo(lerp(pts[i - 1][0], pts[i][0], f), lerp(pts[i - 1][1], pts[i][1], f)); rem -= d
  }
}
function pathLen(pts) { let L = 0; for (let i = 1; i < pts.length; i++) L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); return L }
function pointAt(pts, s) {
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    if (s <= d) return [lerp(pts[i - 1][0], pts[i][0], s / d), lerp(pts[i - 1][1], pts[i][1], s / d)]
    s -= d
  }
  return pts[pts.length - 1]
}
// time series in a box; values array, index range [i0, i1], optional reveal fraction
function series(ctx, vals, i0, i1, x, y, w, h, o = {}) {
  const lo = o.min ?? Math.min(...vals.slice(i0, i1)), hi = o.max ?? Math.max(...vals.slice(i0, i1))
  const n = Math.max(2, i1 - i0), upto = Math.floor(i0 + (n - 1) * clamp(o.reveal ?? 1))
  const X = (i) => x + ((i - i0) / (n - 1)) * w, Y = (v) => y + h - ((v - lo) / (hi - lo || 1)) * h
  ctx.save(); ctx.globalAlpha *= o.alpha ?? 1
  if (o.fill) {
    ctx.beginPath(); ctx.moveTo(X(i0), y + h)
    for (let i = i0; i <= upto; i++) ctx.lineTo(X(i), Y(vals[i]))
    ctx.lineTo(X(upto), y + h); ctx.closePath()
    const g = ctx.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, o.fill); g.addColorStop(1, 'rgba(0,0,0,0)'); ctx.fillStyle = g; ctx.fill()
  }
  ctx.beginPath()
  for (let i = i0; i <= upto; i++) { const px = X(i), py = Y(vals[i]); i === i0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py) }
  ctx.strokeStyle = o.color ?? C.cyan; ctx.lineWidth = o.lw ?? 2; ctx.lineJoin = 'round'
  if (o.glow) { ctx.shadowColor = o.color ?? C.cyan; ctx.shadowBlur = o.glow }
  ctx.stroke()
  ctx.restore()
  return { X, Y, lo, hi, upto }
}

function background(ctx, t, o = {}) {
  ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H)
  const g = ctx.createRadialGradient(W * (o.gx ?? 0.5), H * (o.gy ?? 0.42), 0, W * 0.5, H * 0.5, W * 0.75)
  g.addColorStop(0, o.glow ?? 'rgba(30,58,82,0.40)'); g.addColorStop(1, 'rgba(0,0,0,0)')
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H)
  if (o.grid !== false) {
    const s = 48, dx = (t * (o.drift ?? 4)) % s
    ctx.save(); ctx.strokeStyle = C.grid; ctx.lineWidth = 1; ctx.beginPath()
    for (let x = -s + dx; x < W + s; x += s) { ctx.moveTo(Math.round(x) + 0.5, 0); ctx.lineTo(Math.round(x) + 0.5, H) }
    for (let y = 0; y < H + s; y += s) { ctx.moveTo(0, y + 0.5); ctx.lineTo(W, y + 0.5) }
    ctx.stroke(); ctx.restore()
  }
}
function vignette(ctx, k = 0.55) {
  const g = ctx.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, W * 0.72)
  g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, `rgba(0,0,0,${k})`)
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H)
}
// small top-left provenance label (always shown on model-generated content)
function provenance(ctx, s, alpha = 1, o = {}) {
  ctx.save(); ctx.globalAlpha *= alpha
  const x = o.x ?? 72, y = o.y ?? 64
  ctx.beginPath(); ctx.arc(x + 5, y - 6, 5, 0, 7); ctx.fillStyle = o.color ?? C.amber; ctx.fill()
  text(ctx, s, x + 20, y, { size: 17, weight: 600, track: 2.4, color: o.textColor ?? C.soft, mono: false })
  ctx.restore()
}
function sceneTitle(ctx, s, x, y, alpha, o = {}) {
  text(ctx, s, x, y, { size: o.size ?? 20, weight: 600, track: 5, color: o.color ?? C.cyan, alpha })
}

// ---------------- captions (burned in; same data as subtitles.srt)
function drawCaption(ctx, t, caps, o = {}) {
  const c = caps.find((k) => t >= k.start && t < k.end + 0.05)
  if (!c) return
  const a = Math.min(eout(prog(t, c.start, c.start + 0.12)), 1 - prog(t, c.end - 0.02, c.end + 0.05))
  const rows = c.text.split('\n'), size = 36, lh = 46
  const wmax = Math.max(...rows.map((r) => measure(ctx, r, { size, weight: 500 })))
  const bottom = o.bottom ?? 1040, h = rows.length * lh + 22, y0 = bottom - h
  ctx.save(); ctx.globalAlpha = a
  rr(ctx, W / 2 - wmax / 2 - 26, y0, wmax + 52, h, 12); ctx.fillStyle = 'rgba(4,6,9,0.78)'; ctx.fill()
  rows.forEach((r, i) => text(ctx, r, W / 2, y0 + 13 + lh * (i + 0.5) + 1, { size, weight: 500, align: 'center', base: 'middle', color: '#f3f6f9' }))
  ctx.restore()
}

// ---------------- footage (live-console takes)
const IMG = new Map()
function frameFile(take, srcT) {
  const fr = TL.takes[take], target = fr[0].t + srcT
  let lo = 0, hi = fr.length - 1
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (fr[mid].t <= target) lo = mid; else hi = mid - 1 }
  return `../../build/takes/${take}/${fr[lo].file}`
}
async function loadImg(src) {
  if (IMG.has(src)) return IMG.get(src)
  const im = new Image(); im.src = src; await im.decode()
  IMG.set(src, im)
  if (IMG.size > 90) IMG.delete(IMG.keys().next().value)
  return im
}
// which clip (and source time) is on screen at scene time st
function clipAt(scene, st) {
  const cl = scene.clips || []
  for (const c of cl) {
    if (st < c.at) return null // gap before this clip (motion graphics own the frame)
    if (st < c.at + c.len) {
      let u = st - c.at
      if (c.freeze) { // freeze-frame: hold source time freeze[0] for freeze[1] seconds of screen time
        const fs = (c.freeze[0] - c.src_in) / c.speed
        if (u > fs) u = u < fs + c.freeze[1] ? fs : u - c.freeze[1]
      }
      return { c, src: Math.min(c.src_out, c.src_in + u * c.speed) }
    }
  }
  if (!cl.length) return null
  const c = cl[cl.length - 1]; return { c, src: c.src_out, held: true }
}
// scene time at which a source time of a take is shown
function sceneTimeOf(scene, take, srcT) {
  for (const c of scene.clips || []) {
    if (c.take === take && srcT >= c.src_in - 1e-6 && srcT <= c.src_out + 1e-6) {
      return c.at + (srcT - c.src_in) / c.speed + (c.freeze && srcT > c.freeze[0] ? c.freeze[1] : 0)
    }
  }
  return null
}
const PANEL = { x: 200, y: 22, w: 1520, h: 855, bar: 36 }
// recorded frames are 1600x813 CSS px; frame space (boxes, camera) is CSS px x 1.2 -> 1920 x FOOT_H
const FOOT_H = 813 * 1.2, ZMIN = 1080 / FOOT_H
function camToScreen(cam, fx, fy) {
  const s = PANEL.w / 1920 * cam.z
  return [PANEL.x + PANEL.w / 2 + (fx - cam.cx) * s, PANEL.y + PANEL.bar + PANEL.h / 2 + (fy - cam.cy) * s]
}
function clampCam(cam) {
  const z = Math.max(cam.z, ZMIN), hw = 960 / z, hh = 540 / z
  return { z, cx: clamp(cam.cx, hw, 1920 - hw), cy: clamp(cam.cy, hh, FOOT_H - hh) }
}
// camera keyframes [{t, cx, cy, z}] -> camera at scene time st
function cameraAt(keys, st) {
  if (!keys || !keys.length) return { cx: 960, cy: 540, z: 1 }
  if (st <= keys[0].t) return clampCam(keys[0])
  for (let i = 1; i < keys.length; i++) {
    const a = keys[i - 1], b = keys[i]
    if (st <= b.t) {
      const u = eio(prog(st, b.t - (b.move ?? 1.1), b.t))
      return clampCam({ cx: lerp(a.cx, b.cx, u), cy: lerp(a.cy, b.cy, u), z: lerp(a.z, b.z, u) })
    }
  }
  return clampCam(keys[keys.length - 1])
}
// focus a recorded box (frame px) with the given fill of the panel width
function focus(box, fill = 0.6, pad = {}) {
  const w = box.w + (pad.x ?? 60), h = box.h + (pad.y ?? 60)
  const z = clamp(Math.min(1920 * fill / w, 1080 * 0.82 / h), 1, 2.4)
  return { cx: box.x + box.w / 2 + (pad.dx ?? 0), cy: box.y + box.h / 2 + (pad.dy ?? 0), z }
}
async function drawFootage(ctx, scene, st, cam, o = {}) {
  const ca = clipAt(scene, st)
  if (!ca) return
  const im = await loadImg(frameFile(ca.c.take, ca.src))
  CUR_SRC = { take: ca.c.take, t: ca.src }
  const { x, y, w, h, bar } = PANEL
  ctx.save(); ctx.globalAlpha *= o.alpha ?? 1
  // window shell
  ctx.save(); ctx.shadowColor = 'rgba(0,0,0,0.7)'; ctx.shadowBlur = 60; ctx.shadowOffsetY = 18
  rr(ctx, x, y, w, h + bar, 14); ctx.fillStyle = '#0b0f14'; ctx.fill(); ctx.restore()
  rr(ctx, x, y, w, h + bar, 14); ctx.save(); ctx.clip()
  ctx.fillStyle = '#10151c'; ctx.fillRect(x, y, w, bar)
  ;['#ff5f57', '#febc2e', '#28c840'].forEach((c, i) => { ctx.save(); ctx.beginPath(); ctx.arc(x + 22 + i * 20, y + bar / 2, 6, 0, 7); ctx.fillStyle = c; ctx.globalAlpha *= 0.55; ctx.fill(); ctx.restore() })
  // provenance of the footage: a recording of the public deployment
  ctx.beginPath(); ctx.arc(x + w - 300, y + bar / 2, 5, 0, 7); ctx.fillStyle = C.green; ctx.fill()
  text(ctx, 'RECORDED FROM LIVE DEPLOYMENT', x + w - 288, y + bar / 2 + 1, { size: 12, weight: 700, track: 1.6, color: C.soft, base: 'middle' })
  rr(ctx, x + w / 2 - 230, y + 8, 460, bar - 16, 7); ctx.fillStyle = 'rgba(255,255,255,0.05)'; ctx.fill()
  text(ctx, 'causal-twin.onrender.com', x + w / 2, y + bar / 2 + 1, { size: 15, color: C.soft, align: 'center', base: 'middle' })
  // lock glyph
  ctx.strokeStyle = C.muted; ctx.lineWidth = 1.4; const lx = x + w / 2 - 112, ly = y + bar / 2
  ctx.strokeRect(lx - 5, ly - 1, 10, 8); ctx.beginPath(); ctx.arc(lx, ly - 2, 3.5, Math.PI, 0); ctx.stroke()
  // footage
  ctx.beginPath(); ctx.rect(x, y + bar, w, h); ctx.clip()
  const s = w / 1920 * cam.z
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(im, x + w / 2 - cam.cx * s, y + bar + h / 2 - cam.cy * s, 1920 * s, 1920 * im.height / im.width * s)
  ctx.restore()
  rr(ctx, x, y, w, h + bar, 14); ctx.strokeStyle = 'rgba(148,163,184,0.22)'; ctx.lineWidth = 1; ctx.stroke()
  ctx.restore()
}
// highlight a recorded box on top of the footage
let CUR_SRC = null
function boxCallout(ctx, cam, b, alpha, o = {}) {
  // only while the footage on screen shows the page as it was when the box was measured
  if (!b || !CUR_SRC || CUR_SRC.take !== b.take) return
  if (b.valid) alpha *= Math.min(clamp((CUR_SRC.t - b.valid[0]) / 0.15), clamp((b.valid[1] - CUR_SRC.t) / 0.15))
  if (!(alpha > 0)) return
  const [x1, y1] = camToScreen(cam, b.x - (o.pad ?? 8), b.y - (o.pad ?? 8)), [x2, y2] = camToScreen(cam, b.x + b.w + (o.pad ?? 8), b.y + b.h + (o.pad ?? 8))
  ctx.save(); ctx.globalAlpha *= alpha
  ctx.beginPath(); ctx.rect(PANEL.x, PANEL.y + PANEL.bar, PANEL.w, PANEL.h); ctx.clip()
  rr(ctx, x1, y1, x2 - x1, y2 - y1, 8); ctx.lineWidth = o.lw ?? 2.5; ctx.strokeStyle = o.color ?? C.cyan
  ctx.shadowColor = o.color ?? C.cyan; ctx.shadowBlur = 18; ctx.stroke()
  ctx.restore()
  if (o.label) {
    const side = o.side ?? 'above'
    const ph = (o.size ?? 17) + 16
    const lx = o.lx ?? (side === 'right' ? x2 + 14 : x1), ly = side === 'above' ? y1 - 46 : side === 'right' ? (y1 + y2) / 2 - ph / 2 : y2 + 12
    pill(ctx, o.label, lx, ly, { size: o.size ?? 17, color: o.color ?? C.cyan, stroke: o.color ?? C.cyan, fill: 'rgba(5,7,10,0.88)', alpha, align: o.align, track: 1.2 })
  }
}
