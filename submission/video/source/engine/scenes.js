// CausalTwin film engine — scenes. Data sources (all injected by render.mjs):
//   TL  timeline.json          (edit decision list, captions, recorded-take frame index + markers + boxes)
//   MT  model_trajectories.json (real DigitalTwin trajectories, cooling blockage, seed 9191, paired)
//   ART artifacts.json          (committed ground-truth graph, Phase 2 edge evaluation, Phase 4 per-episode effects)
'use strict'
const EP = 4 // representative paired episode (see production_notes.md)
let B, F, K, CUM = {}
const T1 = 't1_known_blockage', T2 = 't2_robust_weighted_normal', T3 = 't3_telemetry'

function initData() {
  B = MT.blockage.baseline[EP]; F = MT.blockage.coolant_100[EP]; K = MT.blockage.clean_exchanger[EP]
  for (const [k, s] of [['B', B], ['F', F], ['K', K]]) {
    const c = [0]; for (let i = 1; i < s.effective_coolant_flow.length; i++) c.push(c[i - 1] + s.effective_coolant_flow[i])
    const p = [0]; for (let i = 1; i < s.coolant_command.length; i++) p.push(p[i - 1] + s.coolant_command[i])
    CUM[k] = { flow: c, cmd: p }
  }
}
const at = (arr, s) => { const i = clamp(Math.floor(s), 0, arr.length - 1), j = Math.min(arr.length - 1, i + 1); return lerp(arr[i], arr[j], s - Math.floor(s)) }
const LS = (sc, i) => sc.lines[i].start
const LE = (sc, i) => sc.lines[i].start + sc.lines[i].dur
// approximate time a keyword is spoken (character share of the line)
const KW = (sc, i, w) => { const l = sc.lines[i], k = Math.max(0, l.text.indexOf(w)); return l.start + l.dur * (k / l.text.length) }

// ====================================================================== the cooling-loop schematic
const LOOP = {
  hot: [[380, 470], [470, 470], [470, 310], [560, 310]],
  up: [[820, 720], [900, 720], [900, 390]],     // pump -> exchanger (pressure side)
  down: [[620, 390], [620, 720], [700, 720]],   // exchanger -> pump
  out: [[960, 310], [1110, 310]],
}
function pipe(ctx, pts, color, phase, o = {}) {
  ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round'
  ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
  ctx.strokeStyle = '#121922'; ctx.lineWidth = o.w ?? 16; ctx.stroke()
  ctx.strokeStyle = 'rgba(148,163,184,0.20)'; ctx.lineWidth = (o.w ?? 16) - 10; ctx.stroke()
  ctx.setLineDash([10, 16]); ctx.lineDashOffset = -phase
  ctx.strokeStyle = color; ctx.lineWidth = 4; if (o.glow) { ctx.shadowColor = color; ctx.shadowBlur = o.glow } ctx.stroke()
  ctx.restore()
}
function pressureColor(P) {
  if (P < 2.7) return C.cyan
  if (P < 3.0) return C.amber
  return C.red
}
function drawLoop(ctx, t, s, o = {}) {
  const a = o.alpha ?? 1
  ctx.save(); ctx.globalAlpha *= a
  // compressor
  panel(ctx, 130, 400, 250, 210, { r: 18, fill: 'rgba(16,22,30,0.95)', shadow: false })
  text(ctx, 'COMPRESSOR', 130, 386, { size: 16, weight: 600, track: 3, color: C.muted })
  ctx.save(); ctx.translate(215, 505); ctx.rotate(t * 5.5)
  ctx.strokeStyle = 'rgba(165,227,255,0.55)'; ctx.lineWidth = 2
  ctx.beginPath(); ctx.arc(0, 0, 50, 0, 7); ctx.stroke()
  for (let k = 0; k < 6; k++) { ctx.rotate(Math.PI / 3); ctx.beginPath(); ctx.moveTo(8, 0); ctx.quadraticCurveTo(28, 12, 44, 4); ctx.stroke() }
  ctx.restore()
  text(ctx, 'heat_generation', 290, 600, { size: 13, mono: true, color: C.faint, align: 'center' })
  // hot gas line
  pipe(ctx, LOOP.hot, `rgba(251,146,60,${0.55 + 0.4 * clamp((s.T - 30) / 25)})`, t * 70, { w: 14 })
  // exchanger
  panel(ctx, 560, 230, 400, 160, { r: 14, fill: 'rgba(16,22,30,0.95)', shadow: false, stroke: s.clean > 0.01 ? `rgba(52,211,153,${0.3 + 0.5 * s.clean})` : C.line })
  text(ctx, 'HEAT EXCHANGER', 560, 216, { size: 16, weight: 600, track: 3, color: C.muted })
  for (let k = 0; k < 17; k++) { const x = 588 + k * 21; ctx.fillStyle = 'rgba(148,163,184,0.22)'; ctx.fillRect(x, 250, 2, 120) }
  // fouling (blockage_index): amber hatch over a share of the flow area
  const foul = s.blk * (1 - s.clean)
  if (foul > 0.005) {
    ctx.save(); rr(ctx, 562, 232, 396, 156, 13); ctx.clip()
    const wf = 396 * clamp(foul / 0.9)
    ctx.fillStyle = `rgba(245,185,66,${0.10 + 0.22 * foul})`; ctx.fillRect(958 - wf, 232, wf, 156)
    ctx.strokeStyle = `rgba(245,185,66,${0.35 + 0.4 * foul})`; ctx.lineWidth = 2
    for (let x = 958 - wf - 160; x < 958; x += 14) { ctx.beginPath(); ctx.moveTo(x, 388); ctx.lineTo(x + 160, 232); ctx.stroke() }
    ctx.restore()
    pill(ctx, `FOULING  ${s.blk.toFixed(2)}`, 958, 194, { size: 13, color: C.amber, stroke: 'rgba(245,185,66,0.6)', fill: 'rgba(30,22,8,0.85)', align: 'right', mono: true, track: 0.5 })
  }
  if (s.clean > 0.01) pill(ctx, 'CLEAN_EXCHANGER', 958, 194, { size: 14, color: C.green, stroke: 'rgba(52,211,153,0.7)', fill: 'rgba(6,24,18,0.9)', align: 'right', mono: true, track: 0.5, alpha: s.clean })
  // coolant loop
  const flowPhase = s.phase
  pipe(ctx, LOOP.down, C.cyan, flowPhase, { glow: 6 })
  const pc = pressureColor(s.P)
  pipe(ctx, LOOP.up, pc, flowPhase, { glow: s.P > 3 ? 18 : 6 })
  pipe(ctx, LOOP.out, `rgba(251,146,60,${0.35 + 0.5 * clamp((s.T - 30) / 25)})`, t * 50, { w: 12 })
  // pump
  ctx.save(); ctx.translate(760, 720)
  ctx.beginPath(); ctx.arc(0, 0, 60, 0, 7); ctx.fillStyle = '#0f151d'; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = s.forced > 0 ? `rgba(245,185,66,${0.4 + 0.6 * s.forced})` : 'rgba(56,189,248,0.6)'; ctx.stroke()
  ctx.rotate(s.pumpAngle)
  for (let k = 0; k < 5; k++) { ctx.rotate((Math.PI * 2) / 5); ctx.beginPath(); ctx.moveTo(6, 0); ctx.quadraticCurveTo(26, 16, 46, 6); ctx.strokeStyle = 'rgba(165,227,255,0.75)'; ctx.lineWidth = 3; ctx.stroke() }
  ctx.restore()
  text(ctx, 'COOLANT PUMP', 760, 812, { size: 16, weight: 600, track: 3, color: C.muted, align: 'center' })
  // sensors
  const sensor = (x, y, lab, col) => { ctx.beginPath(); ctx.arc(x, y, 14, 0, 7); ctx.fillStyle = '#0b1016'; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = col; ctx.stroke(); text(ctx, lab, x, y + 1, { size: 14, weight: 700, color: col, align: 'center', base: 'middle' }) }
  sensor(1030, 310, 'T', s.T > 40 ? C.amber : C.soft)
  sensor(900, 560, 'P', pc)
  // controller + feedback signal (lag 1)
  panel(ctx, 1000, 520, 180, 70, { r: 12, fill: 'rgba(16,22,30,0.95)', shadow: false, stroke: s.ctrlCut > 0 ? `rgba(240,82,82,${0.3 + 0.5 * s.ctrlCut})` : C.line })
  text(ctx, 'CONTROLLER', 1090, 552, { size: 15, weight: 700, track: 2.5, color: C.soft, align: 'center' })
  text(ctx, 'reacts to T (lag 1)', 1090, 575, { size: 12.5, mono: true, color: C.faint, align: 'center' })
  ctx.save(); ctx.setLineDash([6, 7]); ctx.lineDashOffset = -t * 20; ctx.lineWidth = 2
  ctx.strokeStyle = 'rgba(165,227,255,0.55)'; ctx.beginPath(); ctx.moveTo(1030, 324); ctx.lineTo(1030, 520); ctx.stroke()
  ctx.strokeStyle = s.ctrlCut > 0 ? `rgba(240,82,82,${0.35 + 0.45 * s.ctrlCut})` : 'rgba(165,227,255,0.55)'
  ctx.beginPath(); ctx.moveTo(1000, 555); ctx.lineTo(800, 555); ctx.lineTo(800, 668); ctx.stroke(); ctx.restore()
  if (s.ctrlCut > 0) {
    ctx.save(); ctx.globalAlpha *= s.ctrlCut; ctx.strokeStyle = C.red; ctx.lineWidth = 4; ctx.lineCap = 'round'
    const cx = 870, cy = 555, r = 14; ctx.beginPath(); ctx.moveTo(cx - r, cy - r); ctx.lineTo(cx + r, cy + r); ctx.moveTo(cx + r, cy - r); ctx.lineTo(cx - r, cy + r); ctx.stroke(); ctx.restore()
  }
  ctx.restore()
}
// right-hand readouts with sparklines over the recent history
function readouts(ctx, step, src, o = {}) {
  const rows = [
    { k: 'outlet_temperature', lab: 'OUTLET TEMPERATURE', unit: '°C', fmt: (v) => v.toFixed(1), min: 30, max: 60, col: (v) => (v > 40 ? C.amber : C.soft) },
    { k: 'coolant_pressure', lab: 'COOLANT PRESSURE', unit: 'bar', fmt: (v) => v.toFixed(2), min: 1.5, max: 5.0, col: (v) => (v > 3 ? C.red : v > 2.7 ? C.amber : C.cyan), ref: 3.0 },
    { k: 'coolant_command', lab: 'COOLANT COMMAND', unit: '', fmt: (v) => `${Math.round(v * 100)}%`, min: 0, max: 1.05, col: (v) => (o.forced ? C.amber : C.cyan) },
    { k: 'failure_risk', lab: 'FAILURE RISK (MODEL)', unit: '', fmt: (v) => v.toFixed(2), min: 0, max: 1, col: (v) => (v > 0.5 ? C.red : v > 0.25 ? C.amber : C.soft) },
  ]
  const x = 1240, w = 560, h = 160, gap = 16, y0 = o.y0 ?? 150
  rows.forEach((r, i) => {
    const y = y0 + i * (h + gap), a = o.alpha ?? 1
    const v = at(src[r.k], step), col = r.col(v)
    panel(ctx, x, y, w, h, { r: 14, shadow: false, fill: 'rgba(12,17,24,0.9)', accent: col })
    ctx.save(); ctx.globalAlpha *= a
    text(ctx, r.lab, x + 26, y + 40, { size: 15, weight: 600, track: 2.6, color: C.muted })
    text(ctx, r.fmt(v), x + 26, y + 112, { size: 54, weight: 600, color: col, mono: true, track: -1 })
    if (r.unit) text(ctx, r.unit, x + 26 + measure(ctx, r.fmt(v), { size: 54, weight: 600, mono: true, track: -1 }) + 10, y + 112, { size: 22, color: C.muted })
    const i1 = Math.max(2, Math.floor(step)), i0 = Math.max(0, i1 - 260), sx = x + 270, sw = 262, sy = y + 34, sh = 100
    if (r.ref) {
      const ry = sy + sh - ((r.ref - r.min) / (r.max - r.min)) * sh
      ctx.save(); ctx.setLineDash([5, 6]); ctx.strokeStyle = 'rgba(245,185,66,0.7)'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(sx, ry); ctx.lineTo(sx + sw, ry); ctx.stroke(); ctx.restore()
      text(ctx, 'model ref 3.0', sx + sw, ry - 7, { size: 12, color: C.amber, align: 'right', mono: true })
    }
    if (o.ghost && i1 > 360) {
      const gi0 = Math.max(i0, 360)
      const X = (k) => sx + ((k - i0) / Math.max(1, i1 - i0)) * sw, Y = (val) => sy + sh - ((val - r.min) / (r.max - r.min)) * sh
      ctx.save(); ctx.setLineDash([4, 5]); ctx.strokeStyle = 'rgba(148,163,184,0.55)'; ctx.lineWidth = 1.6; ctx.beginPath()
      for (let k = gi0; k <= i1; k++) { const p = [X(k), Y(o.ghost[r.k][k])]; k === gi0 ? ctx.moveTo(...p) : ctx.lineTo(...p) }
      ctx.stroke(); ctx.restore()
    }
    const X = (k) => sx + ((k - i0) / Math.max(1, i1 - i0)) * sw, Y = (val) => sy + sh - ((clamp(val, r.min, r.max) - r.min) / (r.max - r.min)) * sh
    ctx.beginPath(); for (let k = i0; k <= i1; k++) { const p = [X(k), Y(src[r.k][k])]; k === i0 ? ctx.moveTo(...p) : ctx.lineTo(...p) }
    ctx.strokeStyle = col; ctx.lineWidth = 2.2; ctx.shadowColor = col; ctx.shadowBlur = 8; ctx.stroke(); ctx.shadowBlur = 0
    ctx.beginPath(); ctx.arc(X(i1), Y(src[r.k][i1]), 4.5, 0, 7); ctx.fillStyle = col; ctx.fill()
    ctx.restore()
  })
  if (o.ghost) text(ctx, '- - -  same episode, without forcing (paired)', x + 26, y0 + 4 * (h + gap) + 8, { size: 14, color: C.muted, mono: true })
}
function loopState(t, step, src, key, extra = {}) {
  return {
    T: at(src.outlet_temperature, step), P: at(src.coolant_pressure, step), cmd: at(src.coolant_command, step),
    blk: at(src.blockage_index, step), risk: at(src.failure_risk, step),
    phase: at(CUM[key].flow, step) * 0.9 + t * 8, pumpAngle: at(CUM[key].cmd, step) * 0.32, forced: 0, ctrlCut: 0, clean: 0, ...extra,
  }
}

// ====================================================================== graph layout (ground-truth node set)
const NODE_POS = {
  ambient_temperature: [0.02, 0.10], operating_load: [0.02, 0.70],
  coolant_command: [0.26, 0.02], pump_efficiency: [0.26, 0.26], blockage_index: [0.26, 0.50], bearing_wear: [0.26, 0.86],
  inlet_temperature: [0.52, 0.00], effective_coolant_flow: [0.52, 0.24], coolant_pressure: [0.52, 0.44], heat_generation: [0.52, 0.64], motor_current: [0.52, 0.86],
  outlet_temperature: [0.77, 0.16], bearing_temperature: [0.77, 0.50], vibration: [0.77, 0.84],
  failure_risk: [1.0, 0.36], failure_event: [1.0, 0.70],
}
function graphGeom(ctx, rect, size = 15) {
  const g = {}
  for (const n of ART.nodes) {
    const [u, v] = NODE_POS[n.name]
    const w = measure(ctx, n.name, { size, mono: true }) + 26, h = size + 20
    g[n.name] = { x: rect.x + u * (rect.w - w) + w / 2, y: rect.y + v * rect.h, w, h, n }
  }
  return g
}
function edgeEnds(a, b) {
  const dx = b.x - a.x, dy = b.y - a.y
  const cut = (n, sx, sy) => { const tx = Math.abs(sx) > 1e-6 ? (n.w / 2) / Math.abs(sx) : 1e9, ty = Math.abs(sy) > 1e-6 ? (n.h / 2) / Math.abs(sy) : 1e9; const k = Math.min(tx, ty); return [n.x + sx * k, n.y + sy * k] }
  const L = Math.hypot(dx, dy) || 1
  return [cut(a, dx / L, dy / L), cut(b, -dx / L, -dy / L)]
}
function drawNodes(ctx, g, t0, t, o = {}) {
  ART.nodes.forEach((n, i) => {
    const q = g[n.name], a = eout(prog(t, t0 + i * 0.06, t0 + i * 0.06 + 0.5)) * (o.alpha ?? 1)
    if (a <= 0) return
    const hl = o.highlight?.[n.name]
    ctx.save(); ctx.globalAlpha *= a
    rr(ctx, q.x - q.w / 2, q.y - q.h / 2, q.w, q.h, q.h / 2)
    ctx.fillStyle = hl ? hl.fill : 'rgba(14,20,28,0.96)'; ctx.fill(); ctx.lineWidth = hl ? 2 : 1.2
    ctx.strokeStyle = hl ? hl.stroke : n.role === 'health_state' ? 'rgba(245,185,66,0.45)' : n.role === 'outcome' ? 'rgba(240,82,82,0.45)' : 'rgba(56,189,248,0.40)'; ctx.stroke()
    text(ctx, n.name, q.x, q.y + 1, { size: o.size ?? 15, mono: true, color: hl ? hl.color : C.soft, align: 'center', base: 'middle' })
    ctx.restore()
  })
}

// ====================================================================== scenes
const SCENES = {}

// ---------------------------------------------------------------- 1. the hook
SCENES.s01_hook = (ctx, lt, sc) => {
  const forceT = LE(sc, 1) - 0.95, freezeT = LE(sc, 2) + 0.15
  const stepOf = (x) => (x < forceT ? 200 + (360 - 200) * (x / forceT) : 360 + (600 - 360) * clamp((x - forceT) / (freezeT - forceT)))
  const tt = Math.min(lt, freezeT), step = stepOf(tt), forced = lt >= forceT
  const src = forced ? F : B
  const zoom = 1 + 0.035 * eio(prog(lt, freezeT, freezeT + 2.5)) + 0.012 * lt / 15
  background(ctx, lt, { glow: forced && step > 420 ? 'rgba(90,24,24,0.35)' : 'rgba(30,58,82,0.35)' })
  ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(zoom, zoom); ctx.translate(-W / 2, -H / 2)
  const s = loopState(tt, step, src, forced ? 'F' : 'B', { forced: forced ? eout(prog(lt, forceT, forceT + 0.5)) : 0, ctrlCut: forced ? eout(prog(lt, forceT, forceT + 0.6)) : 0 })
  drawLoop(ctx, tt, s)
  readouts(ctx, step, src, { forced, ghost: forced ? B : null })
  // amber warning: temperature rising
  const warnA = env(lt, 2.0, 0.4, forceT + 0.3, 0.3) * (0.75 + 0.25 * Math.sin(lt * 7))
  if (warnA > 0) pill(ctx, '▲  OUTLET TEMPERATURE RISING', 640, 88, { size: 18, color: C.amber, stroke: C.amber, fill: 'rgba(40,28,6,0.9)', alpha: warnA, align: 'center' })
  if (forced) {
    const a = eout(prog(lt, forceT, forceT + 0.4))
    pill(ctx, 'COOLANT COMMAND  →  100%', 640, 88, { size: 18, color: C.amber, stroke: C.amber, fill: 'rgba(40,28,6,0.9)', alpha: a * env(lt, forceT, 0.3, freezeT, 0.2), align: 'center' })
    const ring = prog(lt, forceT, forceT + 0.9)
    if (ring < 1) { ctx.save(); ctx.globalAlpha *= 1 - ring; ctx.strokeStyle = C.amber; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(760, 720, 60 + ring * 70, 0, 7); ctx.stroke(); ctx.restore() }
    if (s.P > 3.0) pill(ctx, '●  PRESSURE ABOVE MODEL REFERENCE (3.0 bar)', 640, 134, { size: 17, color: C.red, stroke: C.red, fill: 'rgba(40,8,8,0.9)', align: 'center', alpha: eout(prog(lt, forceT + 1.0, forceT + 1.4)) })
  }
  provenance(ctx, 'SYNTHETIC MODEL  ·  COOLING-BLOCKAGE EPISODE  ·  NOT REAL EQUIPMENT DATA', 0.9)
  ctx.restore()
  // freeze: the question
  const fz = eout(prog(lt, freezeT, freezeT + 0.35))
  if (fz > 0) {
    ctx.fillStyle = `rgba(3,4,6,${0.68 * fz})`; ctx.fillRect(0, 0, W, H)
    const a1 = eout(prog(lt, freezeT + 0.05, freezeT + 0.45))
    const y = 470 + 14 * (1 - a1)
    text(ctx, 'WHAT IF THE FIX', W / 2, y, { size: 96, weight: 800, align: 'center', track: 4, alpha: a1 })
    text(ctx, 'MAKES IT WORSE?', W / 2, y + 110, { size: 96, weight: 800, align: 'center', track: 4, alpha: a1, color: '#ffffff' })
    const a2 = eout(prog(lt, freezeT + 0.9, freezeT + 1.5))
    ctx.save(); ctx.globalAlpha = a2; ctx.fillStyle = C.red; ctx.fillRect(W / 2 - 60 * a2, y + 168, 120 * a2, 2); ctx.restore()
    text(ctx, 'THE WRONG FIX', W / 2, y + 220, { size: 26, weight: 700, align: 'center', track: 12, color: C.red, alpha: a2 })
  }
  vignette(ctx, 0.6)
}
SCENES.s01_hook.cues = (sc) => [{ t: 0, k: 'tension' }, { t: 2.0, k: 'warn' }, { t: LE(sc, 1) - 0.95, k: 'force' }, { t: LE(sc, 2) + 0.15, k: 'impact' }]

// ---------------------------------------------------------------- 2. the problem
SCENES.s02_problem = (ctx, lt, sc) => {
  background(ctx, lt)
  const rev = eio(prog(lt, 0.3, LS(sc, 1) + 1.5))
  const strips = [
    { k: 'outlet_temperature', lab: 'outlet_temperature', unit: '°C', col: C.amber },
    { k: 'coolant_pressure', lab: 'coolant_pressure', unit: 'bar', col: C.cyan },
    { k: 'vibration', lab: 'vibration', unit: 'mm/s', col: C.ice },
    { k: 'coolant_command', lab: 'coolant_command', unit: 'fraction', col: '#7dd3fc' },
  ]
  const x = 150, w = 900, h = 118, y0 = 214
  text(ctx, 'OBSERVED SIGNALS', x, 180, { size: 16, weight: 600, track: 3.5, color: C.muted, alpha: env(lt, 0.2) })
  strips.forEach((s, i) => {
    const y = y0 + i * (h + 34), a = env(lt, 0.2 + i * 0.12, 0.5)
    panel(ctx, x - 20, y - 14, w + 40, h + 28, { r: 12, shadow: false, fill: 'rgba(12,17,24,0.7)' })
    ctx.save(); ctx.globalAlpha *= a
    text(ctx, s.lab, x, y + 8, { size: 15, mono: true, color: C.soft })
    text(ctx, s.unit, x + w, y + 8, { size: 13, mono: true, color: C.faint, align: 'right' })
    series(ctx, B[s.k], 0, 719, x, y + 20, w, h - 26, { color: s.col, reveal: rev, lw: 1.8 })
    ctx.restore()
  })
  // prediction panel
  const pa = env(lt, 1.2, 0.6)
  panel(ctx, 1140, 214, 640, 330, { r: 16, alpha: pa })
  ctx.save(); ctx.globalAlpha *= pa
  text(ctx, 'PREDICTION', 1170, 256, { size: 16, weight: 600, track: 3.5, color: C.muted })
  const r = series(ctx, B.failure_risk, 0, 719, 1170, 290, 580, 200, { color: C.red, reveal: rev, min: 0, max: 1, fill: 'rgba(240,82,82,0.25)', lw: 2.4 })
  if (B.failure_risk[r.upto] > 0.25) pill(ctx, 'FAILURE RISK RISING', 1750, 236, { size: 15, color: C.red, stroke: C.red, fill: 'rgba(40,8,8,0.85)', align: 'right', alpha: eout(prog(lt, 4.0, 4.6)) })
  text(ctx, 'failure_risk (synthetic model)', 1170, 520, { size: 13, mono: true, color: C.faint })
  ctx.restore()
  // the missing question
  const qa = env(lt, LS(sc, 1) + 0.3, 0.6)
  panel(ctx, 1140, 574, 640, 280, { r: 16, alpha: qa, stroke: 'rgba(245,185,66,0.35)' })
  ctx.save(); ctx.globalAlpha *= qa
  text(ctx, 'WHICH ACTION CHANGES THE OUTCOME?', 1170, 618, { size: 16, weight: 600, track: 3, color: C.amber })
  ;['Increase coolant', 'Clean the exchanger', 'Reduce load', 'Replace the pump'].forEach((s, i) => {
    const a = eout(prog(lt, LS(sc, 1) + 0.8 + i * 0.35, LS(sc, 1) + 1.3 + i * 0.35))
    text(ctx, s, 1170, 672 + i * 44, { size: 26, color: C.soft, alpha: a })
    text(ctx, '?', 1740, 672 + i * 44, { size: 28, weight: 700, color: C.amber, align: 'right', alpha: a })
  })
  ctx.restore()
  // correlation is not mechanism: arcs between strips
  const ca = env(lt, LS(sc, 2) - 0.1, 0.6)
  if (ca > 0) {
    ctx.save(); ctx.globalAlpha *= ca; ctx.setLineDash([7, 7]); ctx.lineDashOffset = -lt * 25; ctx.lineWidth = 2.2; ctx.strokeStyle = C.amber
    const yA = y0 + h / 2, yD = y0 + 3 * (h + 34) + h / 2, yB = y0 + (h + 34) + h / 2
    ctx.beginPath(); ctx.moveTo(1066, yA); ctx.bezierCurveTo(1122, yA, 1122, yD, 1066, yD); ctx.stroke()
    ctx.beginPath(); ctx.moveTo(1066, yA + 10); ctx.bezierCurveTo(1100, yA + 10, 1100, yB, 1066, yB); ctx.stroke()
    ctx.restore()
    pill(ctx, 'CORRELATED  —  BUT WHICH WAY?', 600, 860, { size: 16, color: C.amber, stroke: C.amber, fill: 'rgba(40,28,6,0.85)', align: 'center', alpha: ca })
  }
  // headline
  const h1 = eout(prog(lt, LS(sc, 0) + 0.2, LS(sc, 0) + 0.8)), h2 = eout(prog(lt, LS(sc, 1) + 0.2, LS(sc, 1) + 0.9))
  text(ctx, 'PREDICTING FAILURE', 150, 120, { size: 44, weight: 800, track: 3, alpha: h1 })
  const w1 = measure(ctx, 'PREDICTING FAILURE', { size: 44, weight: 800, track: 3 })
  text(ctx, '≠', 150 + w1 + 22, 120, { size: 44, weight: 800, color: C.amber, alpha: h2 })
  text(ctx, 'UNDERSTANDING FAILURE', 150 + w1 + 76, 120, { size: 44, weight: 800, track: 3, alpha: h2, color: C.cyan })
  provenance(ctx, 'SYNTHETIC MODEL DATA', 0.8, { x: 1560, y: 64 })
  vignette(ctx, 0.5)
}
SCENES.s02_problem.cues = (sc) => [{ t: 0, k: 'whoosh' }, { t: LS(sc, 1) + 0.2, k: 'tick' }, { t: LS(sc, 2) - 0.1, k: 'tick' }]

// ---------------------------------------------------------------- 3. introducing CausalTwin
function wordmark(ctx, x, y, scale, a, o = {}) {
  ctx.save(); ctx.globalAlpha *= a; ctx.translate(x, y); ctx.scale(scale, scale)
  const name = 'CAUSALTWIN', size = 104, track = 16, tw = measure(ctx, name, { size, weight: 700, track })
  const gx = -tw / 2 - 70
  ctx.beginPath(); ctx.arc(gx, -36, 34, 0, 7); ctx.lineWidth = 5; ctx.strokeStyle = C.cyan; ctx.shadowColor = C.cyan; ctx.shadowBlur = 20; ctx.stroke(); ctx.shadowBlur = 0
  ctx.beginPath(); ctx.arc(gx, -36, 10, 0, 7); ctx.fillStyle = C.cyan; ctx.fill()
  const rev = o.reveal ?? 1
  for (let i = 0; i < name.length; i++) {
    const la = eout(clamp(rev * 1.6 - i * 0.06))
    const px = -tw / 2 + 10 + measure(ctx, name.slice(0, i), { size, weight: 700, track })
    text(ctx, name[i], px, 0 + (1 - la) * 18, { size, weight: 700, track, alpha: la })
  }
  if (o.tag) text(ctx, o.tag, 0, 62, { size: 22, weight: 600, track: 7, color: C.muted, align: 'center', alpha: o.tagA ?? 1 })
  ctx.restore()
}
SCENES.s03_intro = async (ctx, lt, sc) => {
  background(ctx, lt, { glow: 'rgba(20,60,90,0.40)' })
  const move = eio(prog(lt, LS(sc, 0) + 0.2, LS(sc, 0) + 1.4))
  const footT = sc.clips[0].at, fa = eout(prog(lt, footT - 0.2, footT + 0.6))
  wordmark(ctx, lerp(W / 2 + 40, 360, move), lerp(560, 104, move), lerp(1, 0.42, move), 1 - fa, {
    reveal: prog(lt, 0.15, 1.6), tag: 'CAUSAL INTELLIGENCE FOR INDUSTRIAL SYSTEMS', tagA: eout(prog(lt, 1.0, 1.7)) * (1 - move),
  })
  const gA = (1 - fa) * eout(prog(lt, LS(sc, 0) + 0.8, LS(sc, 0) + 1.6))
  if (gA > 0) {
    const g = graphGeom(ctx, { x: 190, y: 250, w: 1540, h: 500 })
    // true contemporaneous mechanisms (evaluation-only ground truth)
    ART.true_edges_lag0.forEach(([s, d], i) => {
      const u = eout(prog(lt, LS(sc, 0) + 1.4 + i * 0.16, LS(sc, 0) + 2.1 + i * 0.16))
      if (u <= 0) return
      const [p, q] = edgeEnds(g[s], g[d])
      ctx.save(); ctx.globalAlpha *= gA * 0.85; ctx.strokeStyle = 'rgba(56,189,248,0.55)'; ctx.lineWidth = 1.6
      polyline(ctx, [p, q], u); ctx.stroke(); ctx.restore()
      if (u > 0.98) arrow(ctx, lerp(p[0], q[0], 0.9), lerp(p[1], q[1], 0.9), q[0], q[1], { color: 'rgba(56,189,248,0.75)', head: 10, alpha: gA, lw: 1.6 })
    })
    // the feedback controller: outlet_temperature[t-1] -> coolant_command[t]
    const fbA = gA * eout(prog(lt, KW(sc, 1, 'feedback') - 0.2, KW(sc, 1, 'feedback') + 0.6))
    if (fbA > 0) {
      const a = g.outlet_temperature, b = g.coolant_command
      ctx.save(); ctx.globalAlpha *= fbA; ctx.setLineDash([8, 7]); ctx.lineDashOffset = -lt * 30; ctx.strokeStyle = C.amber; ctx.lineWidth = 2.6
      ctx.beginPath(); ctx.moveTo(a.x, a.y - a.h / 2); ctx.bezierCurveTo(a.x - 60, a.y - 210, b.x + 120, b.y - 150, b.x + b.w / 2 - 6, b.y - b.h / 2 + 2); ctx.stroke(); ctx.restore()
      pill(ctx, 'FEEDBACK CONTROLLER  ·  LAG 1', (a.x + b.x) / 2 + 70, b.y - 120, { size: 15, color: C.amber, stroke: C.amber, fill: 'rgba(40,28,6,0.9)', align: 'center', alpha: fbA })
    }
    drawNodes(ctx, g, LS(sc, 0) + 0.8, lt, { alpha: gA })
  }
  // stats row
  const stats = [['16', 'VARIABLES'], ['5', 'SCENARIOS'], ['SCM', 'STRUCTURAL CAUSAL MODEL']]
  stats.forEach(([n, l], i) => {
    const a = (1 - fa) * eout(prog(lt, KW(sc, 1, ['sixteen', 'five', 'explicit'][i]) - 0.1, KW(sc, 1, ['sixteen', 'five', 'explicit'][i]) + 0.5))
    const x = 300 + i * 520
    text(ctx, n, x, 860, { size: 60, weight: 700, color: C.cyan, alpha: a, mono: i === 2 ? false : true })
    text(ctx, l, x + measure(ctx, n, { size: 60, weight: 700, mono: i !== 2 }) + 18, 852, { size: 18, weight: 600, track: 4, color: C.soft, alpha: a })
  })
  // synthetic disclosure
  const sa = (1 - fa) * env(lt, LS(sc, 2) + 0.2, 0.5)
  if (sa > 0) pill(ctx, 'SYNTHETIC MODEL  ·  GROUND TRUTH KNOWN, USED ONLY TO EVALUATE', W / 2, 176, { size: 17, color: C.amber, stroke: C.amber, fill: 'rgba(40,28,6,0.92)', align: 'center', alpha: sa })
  // hand-off into the real, deployed console (overview page)
  if (fa > 0) {
    const ss = lt - footT
    const cam = cameraAt([{ t: 0, cx: 960, cy: 540, z: 1.0 }, { t: 3.0, cx: 560, cy: 470, z: 1.28, move: 2.6 }], ss)
    ctx.save(); const sz = lerp(0.9, 1, eout(prog(ss, 0, 0.9))); ctx.translate(W / 2, 470); ctx.scale(sz, sz); ctx.translate(-W / 2, -470)
    await drawFootage(ctx, sc, lt, cam, { alpha: fa, tag: 'LIVE' }); ctx.restore()
  }
  vignette(ctx, 0.45)
}
SCENES.s03_intro.cues = (sc) => [{ t: 0.15, k: 'reveal' }, { t: LS(sc, 0) + 1.4, k: 'graph' }, { t: sc.clips[0].at, k: 'whoosh' }]

// ---------------------------------------------------------------- 4. discovery
SCENES.s04_discovery = async (ctx, lt, sc) => {
  background(ctx, lt)
  const c0 = sc.clips[0], footEnd = c0.at + c0.len, mg = eout(prog(lt, footEnd - 0.5, footEnd + 0.2))
  if (mg < 1) {
    const m = TL.markers.t3, rt = sceneTimeOf(sc, T3, m.telemetry_result) ?? 4
    const cam = cameraAt([{ t: 0, cx: 960, cy: 540, z: 1 }, { t: rt + 1.4, cx: 1000, cy: 640, z: 1.22, move: 1.2 }], lt)
    await drawFootage(ctx, sc, lt, cam, { alpha: 1 - mg })
    pill(ctx, 'LIVE CONSOLE  ·  SYNTHETIC TELEMETRY  ·  POST /api/v1/simulator/generate', PANEL.x + 24, PANEL.y + PANEL.bar + 18, { size: 14, color: C.amber, stroke: C.amber, fill: 'rgba(12,10,4,0.9)', alpha: 1 - mg, mono: true, track: 0.5 })
  }
  if (mg <= 0) return
  ctx.save(); ctx.globalAlpha *= mg
  // left column: method
  text(ctx, 'CAUSAL DISCOVERY', 110, 150, { size: 18, weight: 600, track: 5, color: C.cyan })
  text(ctx, 'PCMCI+', 110, 232, { size: 84, weight: 800, track: 2 })
  let px = 112; ;['TIGRAMITE', 'ParCorr', 'GPDC (diagnostic)', 'PC · GES baselines'].forEach((s, i) => { px += pill(ctx, s, px, i < 2 ? 262 : 300, { size: 14, mono: true, track: 0.5, alpha: eout(prog(lt, footEnd + 0.3 + i * 0.25, footEnd + 0.8 + i * 0.25)) }) + 10; if (i === 1) px = 112 })
  // lag window illustration on three real observed signals
  const lw = env(lt, footEnd + 0.4, 0.6, LS(sc, 3) + 0.4, 0.5)
  if (lw > 0) {
    ctx.save(); ctx.globalAlpha *= lw
    const sig = ['outlet_temperature', 'coolant_command', 'coolant_pressure'], x0 = 110, w = 470
    sig.forEach((k, i) => { const y = 380 + i * 92; text(ctx, k, x0, y - 8, { size: 13, mono: true, color: C.muted }); series(ctx, B[k], 300, 420, x0, y, w, 58, { color: [C.amber, '#7dd3fc', C.cyan][i], lw: 1.6 }) })
    const sweep = 300 + ((lt * 9) % 100)
    const wx = x0 + ((sweep - 300) / 120) * w
    ctx.fillStyle = 'rgba(56,189,248,0.10)'; ctx.fillRect(wx - 16, 360, 32, 290); ctx.strokeStyle = 'rgba(56,189,248,0.5)'; ctx.strokeRect(wx - 16, 360, 32, 290)
    text(ctx, 'τ = 0, 1', wx, 676, { size: 14, mono: true, color: C.cyan, align: 'center' })
    text(ctx, 'conditional-independence tests over', x0, 720, { size: 18, color: C.soft })
    text(ctx, 'lagged and contemporaneous links', x0, 746, { size: 18, color: C.soft })
    ctx.restore()
  }
  // graph: the real Phase 2 output, scored against the evaluation-only ground truth
  const g = graphGeom(ctx, { x: 680, y: 190, w: 1140, h: 600 }, 14)
  const E = ART.edge_evaluation_lag0
  const tpT = LS(sc, 1) + 0.4, fpT = LS(sc, 2) + 0.2, fnT = LS(sc, 3) + 0.6
  E.forEach((e, i) => {
    const a = g[e.source], b = g[e.target]
    if (!a || !b) return
    const [p, q] = edgeEnds(a, b)
    if (e.status === 'TP') {
      const u = eout(prog(lt, tpT + i * 0.12, tpT + 0.5 + i * 0.12)); if (u <= 0) return
      const uncertain = e.orientation !== 'correct', ua = eout(prog(lt, fpT + 0.6, fpT + 1.2))
      ctx.save(); ctx.strokeStyle = C.cyan; ctx.lineWidth = 2; polyline(ctx, [p, q], u); ctx.stroke(); ctx.restore()
      if (u > 0.98) {
        if (e.orientation === 'correct') arrow(ctx, lerp(p[0], q[0], 0.85), lerp(p[1], q[1], 0.85), q[0], q[1], { color: C.cyan, head: 10 })
        else if (ua > 0) { ctx.save(); ctx.globalAlpha *= ua; [p, q].forEach(([x, y]) => { ctx.beginPath(); ctx.arc(lerp(x, (p[0] + q[0]) / 2, 0.08), lerp(y, (p[1] + q[1]) / 2, 0.08), 5, 0, 7); ctx.strokeStyle = C.amber; ctx.lineWidth = 2; ctx.stroke() }); ctx.restore() }
      }
    } else if (e.status === 'FP') {
      const u = eout(prog(lt, fpT + i * 0.06, fpT + 0.5 + i * 0.06)); if (u <= 0) return
      ctx.save(); ctx.setLineDash([6, 6]); ctx.strokeStyle = 'rgba(245,185,66,0.85)'; ctx.lineWidth = 1.8; polyline(ctx, [p, q], u); ctx.stroke(); ctx.restore()
    } else {
      const u = eout(prog(lt, fnT, fnT + 0.6)); if (u <= 0) return
      ctx.save(); ctx.setLineDash([2, 6]); ctx.strokeStyle = 'rgba(240,82,82,0.9)'; ctx.lineWidth = 2; polyline(ctx, [p, q], u); ctx.stroke(); ctx.restore()
    }
  })
  drawNodes(ctx, g, footEnd, lt, { size: 14 })
  // legend
  const la = eout(prog(lt, fpT + 0.4, fpT + 1.0))
  ctx.save(); ctx.globalAlpha *= la
  const ly = 842; let lx = 690
  const leg = (col, dash, s) => { ctx.save(); ctx.setLineDash(dash); ctx.strokeStyle = col; ctx.lineWidth = 2.2; ctx.beginPath(); ctx.moveTo(lx, ly - 6); ctx.lineTo(lx + 34, ly - 6); ctx.stroke(); ctx.restore(); lx += 44; lx += text(ctx, s, lx, ly, { size: 15, color: C.soft }) + 34 }
  leg(C.cyan, [], 'true link found (17)'); leg(C.amber, [6, 6], 'false positive (14)'); leg(C.red, [2, 6], 'missed (2)')
  ctx.beginPath(); ctx.arc(lx + 6, ly - 6, 5, 0, 7); ctx.strokeStyle = C.amber; ctx.lineWidth = 2; ctx.stroke(); lx += 20
  text(ctx, 'orientation uncertain', lx, ly, { size: 15, color: C.soft })
  text(ctx, 'Contemporaneous (lag 0) graph · real Phase 2 output, scored against the evaluation-only ground truth', 690, ly + 30, { size: 13, mono: true, color: C.faint })
  ctx.restore()
  // benchmark numbers (exact committed values)
  const ma = eout(prog(lt, LS(sc, 3) + 0.6, LS(sc, 3) + 1.3))
  if (ma > 0) {
    ctx.save(); ctx.globalAlpha *= ma
    const card = (y, title, p, r, counts) => {
      panel(ctx, 100, y, 500, 150, { r: 14, shadow: false })
      text(ctx, title, 126, y + 36, { size: 14, weight: 600, track: 3, color: C.muted })
      text(ctx, 'precision', 126, y + 74, { size: 15, color: C.muted }); text(ctx, p, 126, y + 118, { size: 44, weight: 700, mono: true, color: C.amber })
      text(ctx, 'recall', 316, y + 74, { size: 15, color: C.muted }); text(ctx, r, 316, y + 118, { size: 44, weight: 700, mono: true, color: C.cyan })
      text(ctx, counts, 586, y + 36, { size: 13, mono: true, color: C.soft, align: 'right' })
    }
    card(390, 'CONTEMPORANEOUS SKELETON', '0.55', '0.89', 'TP 17 · FP 14 · FN 2')
    card(560, 'LAG-1 LINKS', '0.19', '0.91', 'TP 10 · FP 42 · FN 1')
    text(ctx, 'Only 5 of 17 found links are correctly oriented.', 104, 752, { size: 18, color: C.amber })
    text(ctx, 'Synthetic-model benchmark · seed 42 · 50 episodes/scenario', 104, 780, { size: 13, mono: true, color: C.faint })
    ctx.restore()
  }
  ctx.restore()
  vignette(ctx, 0.45)
}
SCENES.s04_discovery.cues = (sc) => [{ t: sc.clips[0].at + sc.clips[0].len - 0.4, k: 'whoosh' }, { t: LS(sc, 1) + 0.4, k: 'graph' }, { t: LS(sc, 2) + 0.2, k: 'tick' }, { t: LS(sc, 3) + 0.6, k: 'tick' }]

// ---------------------------------------------------------------- 5. the causal turn
SCENES.s05_turn = (ctx, lt, sc) => {
  background(ctx, lt)
  const sX = 150, sY = 230, sW = 720, sH = 560
  // header
  const ha = eout(prog(lt, 0.3, 0.9))
  text(ctx, 'coolant_command', 150, 140, { size: 40, mono: true, weight: 600, color: '#7dd3fc', alpha: ha })
  text(ctx, '↔', 150 + measure(ctx, 'coolant_command', { size: 40, mono: true, weight: 600 }) + 24, 140, { size: 40, color: C.muted, alpha: ha })
  text(ctx, 'outlet_temperature', 150 + measure(ctx, 'coolant_command', { size: 40, mono: true, weight: 600 }) + 84, 140, { size: 40, mono: true, weight: 600, color: C.amber, alpha: ha })
  // phase A: the two series move together
  const toScatter = eio(prog(lt, LS(sc, 1) - 0.2, LS(sc, 1) + 1.0))
  if (toScatter < 1) {
    ctx.save(); ctx.globalAlpha *= (1 - toScatter) * eout(prog(lt, 0.4, 1.0))
    series(ctx, B.coolant_command, 0, 719, 150, 260, 1620, 460, { color: '#7dd3fc', reveal: prog(lt, 0.5, 3.0), lw: 2.4 })
    series(ctx, B.outlet_temperature, 0, 719, 150, 260, 1620, 460, { color: C.amber, reveal: prog(lt, 0.5, 3.0), lw: 2.4 })
    text(ctx, 'one synthetic cooling-blockage episode (observed)', 150, 760, { size: 15, mono: true, color: C.faint })
    ctx.restore()
  }
  // phase B: pooled scatter, Spearman +0.98 (Phase 3 committed value: +0.982)
  if (toScatter > 0) {
    const S = MT.scatter, n = S.coolant_command.length
    const tmin = 20, tmax = 80
    ctx.save(); ctx.globalAlpha *= toScatter
    panel(ctx, sX - 30, sY - 30, sW + 60, sH + 80, { r: 16, shadow: false, fill: 'rgba(10,14,20,0.8)' })
    ctx.strokeStyle = 'rgba(148,163,184,0.3)'; ctx.lineWidth = 1; ctx.strokeRect(sX, sY, sW, sH)
    const shown = Math.floor(n * eout(prog(lt, LS(sc, 1) + 0.2, LS(sc, 1) + 3.2)))
    for (let i = 0; i < shown; i++) {
      const x = sX + clamp(S.coolant_command[i] / 1.0) * sW, y = sY + sH - clamp((S.outlet_temperature[i] - tmin) / (tmax - tmin)) * sH
      ctx.fillStyle = 'rgba(125,211,252,0.42)'; ctx.fillRect(x - 1.6, y - 1.6, 3.2, 3.2)
    }
    text(ctx, 'coolant_command →', sX + sW, sY + sH + 34, { size: 15, mono: true, color: C.muted, align: 'right' })
    ctx.save(); ctx.translate(sX - 14, sY); ctx.rotate(-Math.PI / 2); text(ctx, '← outlet_temperature (°C)', 0, 0, { size: 15, mono: true, color: C.muted, align: 'right' }); ctx.restore()
    text(ctx, 'observed telemetry · all five scenarios · synthetic', sX, sY - 44, { size: 14, mono: true, color: C.faint })
    ctx.restore()
    const ra = eout(prog(lt, LS(sc, 1) + 2.2, LS(sc, 1) + 2.8)) * (1 - eio(prog(lt, LS(sc, 2) - 0.2, LS(sc, 2) + 0.5)))
    text(ctx, 'SPEARMAN', 1000, 380, { size: 22, weight: 600, track: 6, color: C.muted, alpha: ra })
    text(ctx, 'ρ = +0.98', 1000, 500, { size: 128, weight: 700, color: C.text, alpha: ra, glow: 'rgba(56,189,248,0.35)' })
    text(ctx, 'pooled observational association (Phase 3: +0.982)', 1004, 552, { size: 17, color: C.muted, alpha: ra })
  }
  // phase C: why — the controller reacts to temperature
  const fa = eout(prog(lt, LS(sc, 2), LS(sc, 2) + 0.7))
  if (fa > 0) {
    ctx.save(); ctx.globalAlpha *= fa
    const N = { T1: [1060, 330], CTL: [1520, 330], CMD: [1520, 600], TT: [1060, 600] }
    const node = (k, lab, col, w = 300) => { const [x, y] = N[k]; panel(ctx, x - w / 2, y - 36, w, 72, { r: 36, shadow: false, stroke: col }); text(ctx, lab, x, y + 1, { size: 19, mono: true, color: col, align: 'center', base: 'middle' }) }
    const cut = eout(prog(lt, KW(sc, 3, 'do-operator') - 0.2, KW(sc, 3, 'do-operator') + 0.5))
    arrow(ctx, 1212, 330, 1376, 330, { color: cut > 0 ? `rgba(240,82,82,${1 - 0.6 * cut})` : C.amber, lw: 3, dash: [8, 6] })
    arrow(ctx, 1520, 368, 1520, 562, { color: cut > 0 ? `rgba(240,82,82,${1 - 0.6 * cut})` : C.amber, lw: 3, dash: [8, 6] })
    arrow(ctx, 1368, 600, 1212, 600, { color: C.cyan, lw: 3 })
    arrow(ctx, 1060, 562, 1060, 368, { color: 'rgba(148,163,184,0.6)', lw: 2, dash: [4, 6] })
    text(ctx, 'next step', 1076, 470, { size: 14, mono: true, color: C.faint })
    text(ctx, 'cooling', 1290, 630, { size: 14, mono: true, color: C.cyan, align: 'center' })
    node('T1', 'outlet_temperature [t−1]', C.amber); node('CTL', 'CONTROLLER', C.soft, 240); node('CMD', 'coolant_command [t]', '#7dd3fc'); node('TT', 'outlet_temperature [t]', C.amber)
    // pulse around the loop
    if (cut < 0.5) {
      const loop = [[1060, 330], [1520, 330], [1520, 600], [1060, 600], [1060, 330]], L = pathLen(loop)
      const [qx, qy] = pointAt(loop, (lt * 260) % L)
      ctx.beginPath(); ctx.arc(qx, qy, 7, 0, 7); ctx.fillStyle = C.ice; ctx.shadowColor = C.ice; ctx.shadowBlur = 16; ctx.fill(); ctx.shadowBlur = 0
    }
    text(ctx, 'The controller raises the command because temperature has already risen.', 1290, 720, { size: 20, color: C.soft, align: 'center', alpha: 1 - cut })
    if (cut > 0) {
      ctx.save(); ctx.globalAlpha *= cut; ctx.strokeStyle = C.red; ctx.lineWidth = 5; ctx.lineCap = 'round'
      ctx.beginPath(); ctx.moveTo(1280, 300); ctx.lineTo(1310, 360); ctx.moveTo(1490, 450); ctx.lineTo(1550, 480); ctx.stroke(); ctx.restore()
      pill(ctx, 'do(coolant_command = x)', 1520, 650, { size: 19, mono: true, align: 'center', alpha: cut, track: 0.5, fill: 'rgba(6,24,36,0.95)' })
      text(ctx, 'the controller equation is replaced; the command is forced', 1290, 730, { size: 18, color: C.cyan, align: 'center', alpha: cut })
    }
    ctx.restore()
  }
  // banner
  const ba = eout(prog(lt, LS(sc, 2) + 1.2, LS(sc, 2) + 1.8))
  if (ba > 0) pill(ctx, 'CORRELATION IS NOT THE INTERVENTIONAL EFFECT', W / 2, 846, { size: 20, color: C.amber, stroke: C.amber, fill: 'rgba(40,28,6,0.92)', align: 'center', alpha: ba, track: 3 })
  // result of the intervention (Phase 3, committed)
  const ia = eout(prog(lt, LE(sc, 3) - 1.6, LE(sc, 3) - 0.8))
  if (ia > 0) {
    ctx.save(); ctx.globalAlpha *= ia
    panel(ctx, 150, 250, 720, 470, { r: 18, fill: 'rgba(8,12,18,0.96)' })
    text(ctx, 'OBSERVED', 190, 320, { size: 18, weight: 600, track: 4, color: C.muted })
    text(ctx, '↑ together', 190, 384, { size: 46, weight: 700, color: C.amber }); text(ctx, 'ρ = +0.98', 520, 384, { size: 34, mono: true, color: C.amber })
    text(ctx, 'do(coolant_command ↑)', 190, 476, { size: 18, weight: 600, track: 1, color: C.cyan, mono: true })
    text(ctx, 'outlet temperature ↓', 190, 540, { size: 46, weight: 700, color: C.cyan })
    text(ctx, '−22.35 °C per unit of command', 190, 590, { size: 26, mono: true, color: C.text })
    text(ctx, '95% CI [−23.09, −21.61] · sustained intervention · Phase 3', 190, 628, { size: 15, mono: true, color: C.muted })
    text(ctx, 'Opposite sign. Same synthetic system.', 190, 684, { size: 20, weight: 600, color: C.soft })
    ctx.restore()
  }
  vignette(ctx, 0.45)
}
SCENES.s05_turn.cues = (sc) => [{ t: LS(sc, 1) + 2.2, k: 'impact_soft' }, { t: LS(sc, 2) + 1.2, k: 'tick' }, { t: KW(sc, 3, 'do-operator'), k: 'cut' }, { t: LE(sc, 3) - 1.6, k: 'confirm' }]

// ---------------------------------------------------------------- 6. intervention evidence
const ACTIONS_BLOCKAGE = [ // estimated ARR and decision bounds, confirmation n = 400, cooling blockage (committed CSV / live console)
  ['CLEAN_EXCHANGER', 0.4216, 0.3851, 0.4589], ['REDUCE_LOAD_050', 0.0687, 0.0598, 0.0781], ['REPLACE_BEARING', 0.0013, 0.0010, 0.0015],
  ['REDUCE_LOAD_065', 0.0020, -0.0066, 0.0103], ['REPLACE_PUMP', 0.00005, -0.0008, 0.0009], ['COOLANT_COMMAND_090', -0.0656, -0.0716, -0.0595],
  ['COOLANT_COMMAND_100', -0.2137, -0.2273, -0.2002],
]
SCENES.s06_evidence = (ctx, lt, sc) => {
  background(ctx, lt)
  const chips = ['PAIRED INTERVENTIONS', 'COMMON RANDOM NUMBERS', 'UNCERTAINTY-AWARE EFFECT ESTIMATION']
  let cx = 150; chips.forEach((s, i) => { cx += pill(ctx, s, cx, 96, { size: 16, alpha: eout(prog(lt, [LS(sc, 0), LS(sc, 1) + 0.4, LS(sc, 2) + 0.6][i], [LS(sc, 0), LS(sc, 1) + 0.4, LS(sc, 2) + 0.6][i] + 0.5)) }) + 14 })
  const toDist = eio(prog(lt, LS(sc, 2) - 0.3, LS(sc, 2) + 1.0))
  // lanes: the same episode, with and without the action
  if (toDist < 1) {
    ctx.save(); ctx.globalAlpha *= 1 - toDist
    const x = 330, w = 1360, lanes = [['BASELINE', B, C.red, 230], ['do(blockage_index = 0.03)   CLEAN_EXCHANGER', K, C.green, 560]]
    const rev = prog(lt, LS(sc, 0) + 0.2, LS(sc, 1) + 1.5)
    lanes.forEach(([lab, src, col, y], i) => {
      panel(ctx, 150, y - 20, 1620, 220, { r: 14, shadow: false, fill: 'rgba(12,17,24,0.8)' })
      text(ctx, lab, 180, y + 18, { size: 16, weight: 600, track: 2, color: i ? C.green : C.soft, mono: i === 1 })
      series(ctx, src.failure_risk, 0, 719, x, y + 40, w, 140, { color: col, reveal: rev, min: 0, max: 1, fill: i ? 'rgba(52,211,153,0.18)' : 'rgba(240,82,82,0.18)', lw: 2.4 })
      text(ctx, 'failure_risk', 180, y + 180, { size: 13, mono: true, color: C.faint })
    })
    const ox = x + (360 / 719) * w
    ctx.save(); ctx.setLineDash([5, 5]); ctx.strokeStyle = 'rgba(165,227,255,0.6)'; ctx.beginPath(); ctx.moveTo(ox, 200); ctx.lineTo(ox, 790); ctx.stroke(); ctx.restore()
    text(ctx, 'action onset (step 360)', ox + 10, 818, { size: 14, mono: true, color: C.ice })
    // shared exogenous noise: the same draws feed both runs (schematic)
    const na = eout(prog(lt, LS(sc, 1) + 0.3, LS(sc, 1) + 1.0))
    if (na > 0) {
      ctx.save(); ctx.globalAlpha *= na
      let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
      for (let i = 0; i < 120; i++) {
        const bx = x + (i / 120) * w, hgt = 6 + rnd() * 22
        ctx.fillStyle = 'rgba(165,227,255,0.55)'; ctx.fillRect(bx, 472 - hgt / 2, 3, hgt)
        if (i % 10 === 0) { ctx.strokeStyle = 'rgba(165,227,255,0.12)'; ctx.beginPath(); ctx.moveTo(bx + 1, 410); ctx.lineTo(bx + 1, 540); ctx.stroke() }
      }
      text(ctx, 'SHARED EXOGENOUS NOISE — identical draws in both runs (schematic)', 180, 440, { size: 14, weight: 600, track: 1.5, color: C.ice, base: 'middle' })
      ctx.restore()
    }
    const da = eout(prog(lt, KW(sc, 1, 'so the difference') - 0.2, KW(sc, 1, 'so the difference') + 0.6))
    if (da > 0) pill(ctx, 'EFFECT ON THIS EPISODE  =  baseline − intervened', 1700, 818 - 40, { size: 16, color: C.green, stroke: C.green, fill: 'rgba(6,24,18,0.9)', align: 'right', alpha: da })
    ctx.restore()
  }
  if (toDist > 0) {
    ctx.save(); ctx.globalAlpha *= toDist
    // histogram of the 400 per-episode effects (committed confirmation run, seed 9191)
    const v = ART.per_episode_clean_exchanger_blockage, x = 150, y = 230, w = 820, h = 470, lo = 0.0, hi = 0.9, nb = 45
    panel(ctx, x - 30, y - 70, w + 60, h + 160, { r: 16, shadow: false, fill: 'rgba(10,14,20,0.85)' })
    text(ctx, 'CLEAN_EXCHANGER · COOLING BLOCKAGE · 400 PAIRED EPISODES', x, y - 30, { size: 15, weight: 600, track: 2, color: C.muted })
    const bins = new Array(nb).fill(0); v.forEach((e) => { bins[clamp(Math.floor(((e - lo) / (hi - lo)) * nb), 0, nb - 1)]++ })
    const mx = Math.max(...bins), grow = eout(prog(lt, LS(sc, 2) + 0.3, LS(sc, 2) + 2.0))
    const X = (e) => x + ((e - lo) / (hi - lo)) * w
    bins.forEach((b, i) => { const bh = (b / mx) * (h - 60) * grow; ctx.fillStyle = 'rgba(56,189,248,0.55)'; ctx.fillRect(x + (i / nb) * w + 1, y + h - bh, w / nb - 2, bh) })
    ctx.strokeStyle = 'rgba(148,163,184,0.35)'; ctx.beginPath(); ctx.moveTo(x, y + h); ctx.lineTo(x + w, y + h); ctx.stroke()
    ;[0, 0.2, 0.4, 0.6, 0.8].forEach((k) => text(ctx, k.toFixed(1), X(k), y + h + 28, { size: 14, mono: true, color: C.faint, align: 'center' }))
    text(ctx, 'per-episode risk reduction', x + w, y + h + 56, { size: 14, mono: true, color: C.muted, align: 'right' })
    const ma = eout(prog(lt, LS(sc, 2) + 2.2, LS(sc, 2) + 2.8))
    ctx.save(); ctx.globalAlpha *= ma
    ctx.fillStyle = 'rgba(56,189,248,0.18)'; ctx.fillRect(X(0.4033), y + 10, X(0.4403) - X(0.4033), h - 10)
    ctx.fillStyle = C.text; ctx.fillRect(X(0.4216) - 1.5, y, 3, h)
    ctx.setLineDash([6, 5]); ctx.strokeStyle = C.amber; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(X(0.3851), y - 6); ctx.lineTo(X(0.3851), y + h); ctx.stroke(); ctx.setLineDash([])
    text(ctx, 'mean +0.4216', X(0.4216) + 10, y + 26, { size: 18, mono: true, weight: 600 })
    text(ctx, 'envelope [+0.4033, +0.4403]', X(0.4216) + 10, y + 52, { size: 15, mono: true, color: C.cyan })
    text(ctx, 'decision lower bound +0.3851', X(0.3851) - 10, y + 26, { size: 15, mono: true, color: C.amber, align: 'right' })
    text(ctx, '(widened ×2: reliability reduced)', X(0.3851) - 10, y + 48, { size: 13, mono: true, color: C.amber, align: 'right' })
    ctx.restore()
    // all seven actions in the same scenario
    const ax = 1080, aw = 700, ay = 230, rowH = 64, x0 = ax + 300, xw = 380, lo2 = -0.25, hi2 = 0.5
    const XX = (e) => x0 + ((e - lo2) / (hi2 - lo2)) * xw
    panel(ctx, ax - 30, ay - 70, aw + 60, rowH * 7 + 150, { r: 16, shadow: false, fill: 'rgba(10,14,20,0.85)' })
    text(ctx, 'ALL TESTED ACTIONS · SAME SCENARIO', ax, ay - 30, { size: 15, weight: 600, track: 2, color: C.muted })
    ctx.strokeStyle = 'rgba(148,163,184,0.45)'; ctx.beginPath(); ctx.moveTo(XX(0), ay); ctx.lineTo(XX(0), ay + rowH * 7); ctx.stroke()
    ACTIONS_BLOCKAGE.forEach(([id, arr, l, u], i) => {
      const a = eout(prog(lt, LS(sc, 2) + 3.0 + i * 0.25, LS(sc, 2) + 3.5 + i * 0.25)); if (a <= 0) return
      const y = ay + i * rowH + rowH / 2, col = arr < -0.01 ? C.red : arr > 0.05 ? C.cyan : C.muted
      ctx.save(); ctx.globalAlpha *= a
      text(ctx, id, ax, y + 6, { size: 15, mono: true, color: col === C.muted ? C.soft : col })
      ctx.fillStyle = col; ctx.fillRect(XX(l), y - 3, Math.max(2, XX(u) - XX(l)), 6)
      ctx.beginPath(); ctx.arc(XX(arr), y, 6, 0, 7); ctx.fill()
      text(ctx, (arr >= 0 ? '+' : '') + arr.toFixed(4), ax + aw, y + 6, { size: 15, mono: true, color: col, align: 'right' })
      ctx.restore()
    })
    text(ctx, '0', XX(0), ay + rowH * 7 + 26, { size: 14, mono: true, color: C.faint, align: 'center' })
    text(ctx, 'estimated ARR with decision bounds', ax, ay + rowH * 7 + 56, { size: 14, mono: true, color: C.muted })
    ctx.restore()
  }
  provenance(ctx, 'SYNTHETIC MODEL  ·  CONFIRMATION RUN, SEED 9191', 0.85, { x: 1260, y: 64 })
  vignette(ctx, 0.45)
}
SCENES.s06_evidence.cues = (sc) => [{ t: LS(sc, 0), k: 'tick' }, { t: LS(sc, 1) + 0.3, k: 'data' }, { t: LS(sc, 2) - 0.3, k: 'whoosh' }, { t: LS(sc, 2) + 2.2, k: 'tick' }]

// ---------------------------------------------------------------- 7. real product demonstration
function modeTag(ctx, s, a, col = C.cyan) { if (a > 0) pill(ctx, s, PANEL.x + 20, PANEL.y + PANEL.bar + 18, { size: 16, color: col, stroke: col, fill: 'rgba(5,7,10,0.92)', alpha: a, track: 1.5 }) }
SCENES.s07_demo = async (ctx, lt, sc) => {
  background(ctx, lt, { grid: true })
  const m = TL.markers.t1, b = TL.boxes[T1], tm = (k, d = 0) => sceneTimeOf(sc, T1, m[k] + d)
  const grid = { cx: 1067, cy: 352, z: 1.72 }
  const keys = [
    { t: 0, cx: 960, cy: 540, z: 1 },
    { t: tm('blockage_selected', -0.6), cx: 470, cy: 600, z: 1.32, move: 1.3 },
    { t: tm('run_clicked', 0.1), cx: 560, cy: 720, z: 1.3, move: 1.0 },
    { t: tm('result_arrived', 1.6), cx: 1210, cy: 330, z: 1.18, move: 1.4 },
    { t: LS(sc, 1) + 0.9, cx: 1080, cy: 250, z: 1.55, move: 1.2 },
    { t: LS(sc, 2) + 0.6, ...grid, move: 1.2 },
    { t: LS(sc, 3) + 0.2, cx: 1210, cy: 330, z: 1.2, move: 1.2 },
    { t: sc.clips[2].at + 1.6, cx: 1240, cy: 560, z: 1.12, move: 1.4 },
  ]
  const cam = cameraAt(keys, lt)
  await drawFootage(ctx, sc, lt, cam)
  modeTag(ctx, 'KNOWN SCENARIO  ·  COOLING BLOCKAGE', env(lt, tm('blockage_selected', 0.2), 0.4))
  // callouts on the real numbers (boxes recorded from the live page)
  boxCallout(ctx, cam, b.summary_title, env(lt, LS(sc, 1) + 1.4, 0.4, LS(sc, 2) + 0.4), { color: C.cyan, label: 'SELECTED ACTION', side: 'right' })
  boxCallout(ctx, cam, b.n_value, env(lt, KW(sc, 2, '400') + 0.2, 0.35, KW(sc, 2, 'estimated') + 0.4), { color: C.cyan, label: 'CONFIRMATION EPISODES · SEED 9191', side: 'below' })
  boxCallout(ctx, cam, b.arr_value, env(lt, KW(sc, 2, 'estimated'), 0.35, KW(sc, 2, 'decision lower') + 0.3), { color: C.cyan, label: 'POINT ESTIMATE', side: 'below' })
  boxCallout(ctx, cam, b.lb_value, env(lt, KW(sc, 2, 'decision lower'), 0.35, LE(sc, 2) + 0.6), { color: C.cyan, label: 'RANKING OBJECTIVE', side: 'below' })
  boxCallout(ctx, cam, b.summary_badge, env(lt, LS(sc, 3) + 1.2, 0.4, LE(sc, 3) + 0.5), { color: C.amber, label: 'CONDITIONAL — NOT UNCONDITIONAL', side: 'right' })
  boxCallout(ctx, cam, b.reliability_badge, env(lt, KW(sc, 3, 'reliability') + 0.1, 0.4, LE(sc, 3) + 0.5), { color: C.amber, label: 'RELIABILITY: REDUCED', side: 'below', align: 'right', lx: undefined })
  boxCallout(ctx, cam, b.reliability_flags, env(lt, KW(sc, 3, 'console') - 0.2, 0.4, LE(sc, 3) + 0.5), { color: C.amber })
  boxCallout(ctx, cam, b.row_clean, env(lt, sc.clips[2].at + 2.2, 0.4), { color: C.cyan, label: 'RANKED BY DECISION LOWER BOUND', side: 'above' })
}
SCENES.s07_demo.cues = (sc) => {
  const m = TL.markers.t1, tm = (k) => sceneTimeOf(sc, T1, m[k])
  return [{ t: 0, k: 'whoosh' }, ...['console_open', 'blockage_selected', 'run_clicked'].map((k) => ({ t: tm(k) - 0.05, k: 'click' })), { t: tm('result_arrived'), k: 'confirm' }]
}

// ---------------------------------------------------------------- 8. the wrong fix revealed
SCENES.s08_wrongfix = async (ctx, lt, sc) => {
  background(ctx, lt, { glow: 'rgba(80,20,20,0.30)' })
  const b = TL.boxes[T1], cl = sc.clips
  const onClip = (i) => lt >= cl[i].at && lt < cl[i].at + cl[i].len
  const row100 = b.row_coolant100, alt7 = { ...b.row_coolant90, y: b.row_coolant90.y + 86 }
  let cam
  if (onClip(0) || lt < cl[0].at + cl[0].len + 0.01) cam = { cx: 1240, cy: 470, z: 1.42 }
  else if (onClip(1)) cam = cameraAt([{ t: cl[1].at, cx: 1214, cy: 400, z: 1.35 }, { t: cl[1].at + 1.6, cx: 1214, cy: 420, z: 2.05, move: 1.4 }], lt)
  else if (onClip(2)) cam = cameraAt([{ t: cl[2].at, cx: 1212, cy: 380, z: 1.38 }], lt)
  else if (onClip(3)) cam = { cx: 1240, cy: 470, z: 1.42 }
  else cam = cameraAt([{ t: cl[4].at, cx: 1240, cy: 560, z: 1.12 }], lt)
  const inter = !clipAt(sc, lt)
  if (!inter) {
    await drawFootage(ctx, sc, lt, cam)
    if (onClip(0) || onClip(3)) boxCallout(ctx, cam, row100, 0.95, { color: C.red, label: 'COOLANT_COMMAND_100  ·  REJECTED · HARMFUL', side: 'above' })
    if (onClip(1)) {
      boxCallout(ctx, cam, b.pressure_value, env(lt, cl[1].at + 1.8, 0.4), { color: C.amber, label: '4.279 bar  >  3 bar model reference', side: 'right' })
    }
    if (onClip(2)) boxCallout(ctx, cam, b.chart_row, env(lt, cl[2].at + 1.2, 0.4), { color: C.red, label: 'FAILURE RISK  0.4332 → 0.6470   ·   ARR −0.2137', side: 'above' })
    if (onClip(4)) {
      boxCallout(ctx, cam, b.row_clean, env(lt, cl[4].at + 0.4, 0.4), { color: C.cyan, label: 'SELECTED: CLEAN THE HEAT EXCHANGER', side: 'above' })
      boxCallout(ctx, cam, alt7, env(lt, cl[4].at + 0.2, 0.4), { color: C.red, label: 'REJECTED · HARMFUL', side: 'below' })
    }
    if (onClip(1) || onClip(2)) pill(ctx, 'SYNTHETIC MODEL REFERENCE — NOT A CERTIFIED SAFETY LIMIT', W / 2, PANEL.y + PANEL.bar + PANEL.h - 62, { size: 17, color: C.amber, stroke: C.amber, fill: 'rgba(20,14,4,0.94)', align: 'center', alpha: env(lt, cl[1].at + 0.6, 0.4, cl[2].at + cl[2].len, 0.3) })
  } else {
    // interstitial: the paradox in the model's own numbers (committed action_variable_effects.csv, n = 400)
    const t0 = cl[0].at + cl[0].len, a = env(lt, t0, 0.35, cl[1].at + 0.2, 0.35)
    ctx.save(); ctx.globalAlpha *= a
    text(ctx, 'do(coolant_command = 1.0)', W / 2, 190, { size: 46, mono: true, weight: 600, color: C.amber, align: 'center' })
    text(ctx, 'COOLING BLOCKAGE · window means over 400 paired episodes · synthetic model', W / 2, 236, { size: 17, color: C.muted, align: 'center' })
    const rows = [
      ['OUTLET TEMPERATURE', '55.4', '51.2', '°C', 'cooler', C.cyan, '↓'],
      ['COOLANT PRESSURE', '2.91', '4.28', 'bar', 'above the 3.0 bar model reference', C.red, '↑'],
      ['FAILURE RISK', '0.433', '0.647', '', 'risk rises by 0.214', C.red, '↑'],
    ]
    rows.forEach(([lab, v0, v1, u, note, col, dir], i) => {
      const ra = eout(prog(lt, t0 + 0.4 + i * [0, 1.6, 2.9][i] / Math.max(1, i), t0 + 0.9 + i * [0, 1.6, 2.9][i] / Math.max(1, i)))
      const y = 360 + i * 170
      ctx.save(); ctx.globalAlpha *= ra
      panel(ctx, 300, y - 70, 1320, 140, { r: 16, shadow: false, accent: col })
      text(ctx, lab, 340, y - 22, { size: 17, weight: 600, track: 3, color: C.muted })
      text(ctx, v0, 340, y + 42, { size: 56, mono: true, weight: 600, color: C.soft })
      text(ctx, '→', 560, y + 40, { size: 46, color: C.muted })
      text(ctx, v1 + (u ? ' ' + u : ''), 640, y + 42, { size: 56, mono: true, weight: 700, color: col })
      text(ctx, dir + '  ' + note, 1580, y + 30, { size: 24, weight: 600, color: col, align: 'right' })
      ctx.restore()
    })
    ctx.restore()
  }
}
SCENES.s08_wrongfix.cues = (sc) => [{ t: 0, k: 'drop' }, { t: sc.clips[0].at + sc.clips[0].len, k: 'impact' }, { t: sc.clips[1].at, k: 'whoosh' }, { t: sc.clips[4].at, k: 'confirm' }]

// ---------------------------------------------------------------- 9. scenario-aware decisions
SCENES.s09_scenarios = async (ctx, lt, sc) => {
  background(ctx, lt)
  const m = TL.markers.t2, b = TL.boxes[T2], tm = (k, d = 0) => sceneTimeOf(sc, T2, m[k] + d), cl = sc.clips
  const keys = [
    { t: 0, cx: 900, cy: 540, z: 1.05 },
    { t: tm('robust_result', 0.7), cx: 1100, cy: 330, z: 1.55, move: 0.9 },
    { t: cl[1].at + 0.5, cx: 520, cy: 560, z: 1.25, move: 0.7 },
    { t: tm('weighted_probs', -0.2), cx: 380, cy: 600, z: 1.55, move: 0.8 },
    { t: tm('weighted_result', 0.3), cx: 1100, cy: 330, z: 1.55, move: 0.8 },
    { t: cl[2].at + 0.6, cx: 560, cy: 600, z: 1.2, move: 0.7 },
    { t: tm('normal_result', 0.9), cx: 1000, cy: 240, z: 1.45, move: 0.9 },
  ]
  const cam = cameraAt(keys, lt)
  await drawFootage(ctx, sc, lt, cam)
  const inC = (i) => lt >= cl[i].at && lt < cl[i].at + cl[i].len
  modeTag(ctx, 'ROBUST  ·  MAXIMIN OVER COOLING BLOCKAGE + PUMP DEGRADATION', inC(0) ? env(lt, 0.3, 0.4, cl[0].at + cl[0].len, 0.25) : 0)
  modeTag(ctx, 'WEIGHTED  ·  OPERATOR-SUPPLIED PROBABILITIES', inC(1) ? env(lt, cl[1].at + 0.2, 0.4, cl[1].at + cl[1].len, 0.25) : 0, C.amber)
  modeTag(ctx, 'KNOWN SCENARIO  ·  NORMAL OPERATION', inC(2) ? env(lt, cl[2].at + 0.2, 0.4) : 0)
  boxCallout(ctx, cam, b.robust_lb, env(lt, tm('robust_result', 1.4), 0.3, cl[0].at + cl[0].len, 0.2), { color: C.cyan, label: 'WORST-CASE DECISION LOWER BOUND', side: 'below' })
  boxCallout(ctx, cam, b.weighted_inputs, env(lt, tm('weighted_probs', 0.3) + 0.15, 0.3, tm('weighted_probs', 0.3) + cl[1].freeze[1] - 0.05, 0.2), { color: C.amber, label: 'ILLUSTRATIVE  0.6 / 0.4  —  NOT INFERRED', side: 'below' })
  boxCallout(ctx, cam, b.weighted_lb, env(lt, tm('weighted_result', 1.0), 0.3, cl[1].at + cl[1].len, 0.2), { color: C.cyan, label: 'EXPECTED DECISION LOWER BOUND', side: 'below' })
  boxCallout(ctx, cam, b.normal_badge, env(lt, tm('normal_result', 1.6), 0.4), { color: C.cyan, label: 'NO ACTION HAS A MATERIAL BENEFIT', side: 'right' })
}
SCENES.s09_scenarios.cues = (sc) => {
  const m = TL.markers.t2, tm = (k) => sceneTimeOf(sc, T2, m[k])
  return [{ t: 0, k: 'whoosh' }, ...['robust_run', 'weighted_run', 'normal_run'].map((k) => ({ t: tm(k), k: 'click' })), ...['robust_result', 'weighted_result', 'normal_result'].map((k) => ({ t: tm(k), k: 'confirm' }))]
}

// ---------------------------------------------------------------- 10. proof of execution
SCENES.s10_proof = (ctx, lt, sc) => {
  background(ctx, lt, { glow: 'rgba(20,60,90,0.42)' })
  const tiles = [['302', 'BACKEND TESTS', 'pytest · scientific properties'], ['53', 'FRONTEND TESTS', 'vitest · lint · typecheck · build'], ['8/8', 'LIVE DEPLOYMENT CHECKS', 'smoke test against the public URLs'], ['LIVE', 'WEB APPLICATION', 'FastAPI + React on Render']]
  tiles.forEach(([n, l, s], i) => {
    const a = eout(prog(lt, 0.3 + i * 0.35, 0.9 + i * 0.35)), x = 150 + i * 412, y = 200
    ctx.save(); ctx.globalAlpha *= a
    panel(ctx, x, y + (1 - a) * 20, 380, 300, { r: 18, accent: i === 3 ? C.green : C.cyan })
    let shown = n
    if (/^\d+$/.test(n)) shown = String(Math.round(Number(n) * eout(prog(lt, 0.3 + i * 0.35, 1.5 + i * 0.35))))
    if (n === '8/8') shown = `${Math.round(8 * eout(prog(lt, 1.0, 2.0)))}/8`
    text(ctx, shown, x + 34, y + 150, { size: 104, weight: 700, mono: i < 3, color: i === 3 ? C.green : C.text })
    text(ctx, l, x + 36, y + 214, { size: 18, weight: 700, track: 3, color: C.soft })
    text(ctx, s, x + 36, y + 250, { size: 16, color: C.muted })
    ctx.restore()
  })
  const sa = eout(prog(lt, LS(sc, 0) + 2.0, LS(sc, 0) + 2.8))
  text(ctx, 'Python · NumPy · SciPy · Tigramite · FastAPI · React · TypeScript · Vite · Render', W / 2, 600, { size: 22, color: C.soft, align: 'center', alpha: sa, track: 1 })
  const ua = eout(prog(lt, LS(sc, 0) + 4.0, LS(sc, 0) + 4.8))
  text(ctx, 'causal-twin.onrender.com', W / 2, 700, { size: 54, weight: 600, color: C.cyan, align: 'center', alpha: ua, glow: 'rgba(56,189,248,0.4)' })
  const da = eout(prog(lt, LS(sc, 1), LS(sc, 1) + 0.6))
  if (da > 0) pill(ctx, 'Results are conditional on a synthetic structural causal model. Not a real-equipment safety certification.', W / 2, 776, { size: 17, color: C.amber, stroke: 'rgba(245,185,66,0.6)', fill: 'rgba(30,22,8,0.9)', align: 'center', alpha: da, weight: 500, track: 0.3 })
  vignette(ctx, 0.45)
}
SCENES.s10_proof.cues = () => [0.3, 0.65, 1.0, 1.35].map((t) => ({ t, k: 'tick' }))

// ---------------------------------------------------------------- 11. closing
SCENES.s11_close = (ctx, lt, sc) => {
  background(ctx, lt, { glow: 'rgba(20,60,90,0.38)' })
  const dim = eio(prog(lt, LS(sc, 0) - 0.2, LS(sc, 0) + 0.8))
  const step = 560 + lt * 8
  const s = loopState(lt, step, K, 'K', { clean: 1 })
  ctx.save(); ctx.globalAlpha *= 1 - 0.82 * dim
  drawLoop(ctx, lt, s)
  readouts(ctx, step, K, {})
  const ghost = 1 - eio(prog(lt, 0.2, 1.6))
  if (ghost > 0) pill(ctx, 'COOLANT_COMMAND_100  ·  REJECTED', 760, 860, { size: 16, color: C.red, stroke: C.red, fill: 'rgba(40,8,8,0.85)', align: 'center', alpha: ghost, mono: true, track: 0.5 })
  provenance(ctx, 'SYNTHETIC MODEL  ·  SAME EPISODE WITH do(CLEAN_EXCHANGER)', 0.9)
  ctx.restore()
  if (dim > 0) {
    wordmark(ctx, W / 2 + 40, 360, 0.82, dim, { reveal: prog(lt, LS(sc, 0) - 0.1, LS(sc, 0) + 0.9), tag: 'CAUSAL INTELLIGENCE CONSOLE', tagA: eout(prog(lt, LS(sc, 0) + 0.6, LS(sc, 0) + 1.2)) })
    const a1 = eout(prog(lt, LS(sc, 1), LS(sc, 1) + 0.5)), a2 = eout(prog(lt, KW(sc, 1, 'Understand'), KW(sc, 1, 'Understand') + 0.5))
    text(ctx, "DON'T JUST PREDICT THE FAILURE.", W / 2, 580, { size: 54, weight: 800, align: 'center', track: 3, alpha: a1 })
    text(ctx, 'UNDERSTAND WHAT CHANGES IT.', W / 2, 656, { size: 54, weight: 800, align: 'center', track: 3, alpha: a2, color: C.cyan })
    text(ctx, 'causal-twin.onrender.com', W / 2, 760, { size: 30, weight: 500, align: 'center', color: C.soft, alpha: a2 })
  }
  vignette(ctx, 0.5)
}
SCENES.s11_close.cues = (sc) => [{ t: LS(sc, 0) - 0.2, k: 'resolve' }]
