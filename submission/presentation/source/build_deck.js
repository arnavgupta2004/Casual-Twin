// Builds the SNH'26 submission deck for CausalTwin as an editable PowerPoint (version 2: refined, less visible text).
//   node build_deck.js <out.pptx>
// Every number on a slide is listed with its source in ../claim_audit.md. Speaker notes come from notes.js, which
// write_notes_md.js also turns into ../presenter_notes.md, so slides and notes cannot drift apart.
// Version 1 of this generator is kept in archive/presentation_v1/build_deck_v1.js.
const pptxgen = require('pptxgenjs')
const path = require('path')
const { NOTES } = require('./notes')

const OUT = process.argv[2] || path.join(__dirname, '..', 'CausalTwin_SNH26_Presentation.pptx')
const UI = (f) => path.join(__dirname, 'ui', f)

// ---------------------------------------------------------------- design tokens (match the console and the film)
const BG = '0B0F14', PANEL = '111820', PANEL2 = '0E141B', LINE = '233041', TEXT = 'E6EDF3', SOFT = 'B4C0CE', MUTED = '8593A6'
const CYAN = '38BDF8', AMBER = 'F5B942', RED = 'F26464', GREEN = '34D399'
const GREEN_BG = '0C1A17', GREEN_LN = '1E5B48', RED_BG = '1E1012', RED_LN = '6B2A2E', AMBER_BG = '1A160C', AMBER_LN = '5C4718'
const SANS = 'Arial', MONO = 'Consolas'
const W = 13.333, M = 0.6, CW = W - 2 * M

const pres = new pptxgen()
pres.layout = 'LAYOUT_WIDE'
pres.author = 'Arnav Gupta'
pres.title = 'CausalTwin — Causal Intelligence Console (SNH\'26, AI track, SNH-AI-01)'
pres.subject = 'SNH\'26 official PPT submission'
pres.theme = { headFontFace: SANS, bodyFontFace: SANS }

const FOOT = 'CausalTwin  ·  SNH\'26  ·  Track: AI  ·  SNH-AI-01'
pres.defineSlideMaster({
  title: 'CT_CONTENT',
  background: { color: BG },
  objects: [
    { text: { text: FOOT, options: { x: M, y: 7.02, w: 6, h: 0.3, fontFace: SANS, fontSize: 11, color: MUTED, margin: 0, valign: 'middle' } } },
    { text: { text: 'All results: synthetic structural causal model, not real-equipment data', options: { x: 5.6, y: 7.02, w: 6.6, h: 0.3, fontFace: SANS, fontSize: 11, color: MUTED, margin: 0, align: 'right', valign: 'middle' } } },
    { placeholder: { options: { name: 'title', type: 'title', x: M, y: 0.8, w: CW, h: 0.75, fontFace: SANS, fontSize: 32, bold: true, color: TEXT, margin: 0, valign: 'top', align: 'left' }, text: '' } },
  ],
  slideNumber: { x: 12.33, y: 7.02, w: 0.4, h: 0.3, fontFace: SANS, fontSize: 11, color: MUTED, align: 'right' },
})
pres.defineSlideMaster({ title: 'CT_TITLE', background: { color: BG }, objects: [] })

// ---------------------------------------------------------------- helpers
function T(slide, text, o = {}) {
  slide.addText(text, { isTextBox: true, margin: 0, fontFace: o.mono ? MONO : SANS, color: TEXT, fontSize: 18, valign: 'top', ...o, mono: undefined })
}
function box(slide, x, y, w, h, o = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: o.r ?? 0.08, fill: { color: o.fill ?? PANEL }, line: { color: o.line ?? LINE, width: o.lw ?? 0.75 } })
}
function label(slide, text, x, y, w, color = MUTED, o = {}) {
  T(slide, text.toUpperCase(), { x, y, w, h: 0.28, fontSize: o.size ?? 13, color, bold: true, charSpacing: 2, ...o, size: undefined })
}
function kicker(slide, n, name) {
  T(slide, [{ text: n + '  ', options: { color: CYAN, bold: true } }, { text: name, options: { color: SOFT, bold: true } }], { x: M, y: 0.4, w: 10, h: 0.3, fontSize: 13, charSpacing: 3 })
}
function arrow(slide, x, y, w, color = CYAN, o = {}) {
  slide.addShape(pres.shapes.LINE, { x, y, w, h: 0, flipH: !!o.back, line: { color, width: o.width ?? 2, endArrowType: 'triangle' } })
}
function pill(slide, text, x, y, w, color, o = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: o.h ?? 0.36, rectRadius: 0.18, fill: { color: o.fill ?? PANEL2 }, line: { color, width: 1 } })
  T(slide, text, { x, y, w, h: o.h ?? 0.36, fontSize: o.size ?? 13, color, bold: true, align: 'center', valign: 'middle', mono: o.mono })
}
function circleNum(slide, n, x, y, d, color = CYAN, fill = '0F2A3A') {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color, width: 1 } })
  T(slide, String(n), { x, y, w: d, h: d, fontSize: 16, bold: true, color, align: 'center', valign: 'middle' })
}
function addSlide(master, section) { return pres.addSlide({ masterName: master, sectionTitle: section }) }
const SEC = ['01 Basic Information', '02 Problem & Context', '03 Solution Overview', '04 Track-Specific Guidance (AI)', '05 Impact & Demo Summary', 'AI Track Checklist']
SEC.forEach((s) => pres.addSection({ title: s }))
let sn = 0
function notes(slide) { slide.addNotes(NOTES[sn++].notes) }
const LIVE = 'https://causal-twin.onrender.com', CODE = 'https://github.com/arnavgupta2004/Casual-Twin'

// ================================================================ 1. BASIC INFORMATION (title slide)
{
  const s = addSlide('CT_TITLE', SEC[0])
  kicker(s, '01', 'BASIC INFORMATION')
  T(s, 'SNH\'26  —  BUILD. BREAK. INNOVATE.', { x: M, y: 0.8, w: 7, h: 0.35, fontSize: 13, color: MUTED, bold: true, charSpacing: 2 })
  T(s, 'CausalTwin', { x: M, y: 1.4, w: 6.6, h: 1.15, fontSize: 66, bold: true })
  T(s, 'Causal Intelligence Console', { x: M, y: 2.55, w: 6.6, h: 0.55, fontSize: 28, color: CYAN })
  T(s, 'Don\'t just predict the failure.\nUnderstand what changes it.', { x: M, y: 3.25, w: 6.6, h: 0.95, fontSize: 21, color: SOFT, italic: true, lineSpacingMultiple: 1.05 })
  // the decision in two numbers
  const cw = 3.1
  box(s, M, 4.45, cw, 1.6, { fill: GREEN_BG, line: GREEN_LN })
  T(s, '+0.422', { x: M + 0.25, y: 4.58, w: cw - 0.4, h: 0.8, fontSize: 46, bold: true, color: GREEN, mono: true })
  T(s, 'Clean the heat exchanger', { x: M + 0.25, y: 5.45, w: cw - 0.4, h: 0.4, fontSize: 16, color: TEXT })
  box(s, M + cw + 0.25, 4.45, cw, 1.6, { fill: RED_BG, line: RED_LN })
  T(s, '−0.214', { x: M + cw + 0.5, y: 4.58, w: cw - 0.4, h: 0.8, fontSize: 46, bold: true, color: RED, mono: true })
  T(s, 'Force coolant to 100%', { x: M + cw + 0.5, y: 5.45, w: cw - 0.4, h: 0.4, fontSize: 16, color: TEXT })
  T(s, 'Change in modelled failure risk (probability units) under cooling blockage, 400 paired episodes. Synthetic model.', { x: M, y: 6.2, w: 6.45, h: 0.5, fontSize: 12, color: MUTED })
  // official fields
  const X = 7.25, Wc = W - X - M, tx = X + 0.35, tw = Wc - 0.7
  box(s, X, 1.2, Wc, 5.15)
  let y = 1.36
  const field = (k, v, o = {}) => {
    label(s, k, tx, y, tw, MUTED, { size: 12 })
    T(s, v, { x: tx, y: y + 0.28, w: tw, h: o.h ?? 0.38, fontSize: o.size ?? 20, color: o.color ?? TEXT, bold: true, mono: o.mono })
    y += 0.28 + (o.h ?? 0.38) + (o.gap ?? 0.1)
  }
  field('Full name', 'Arnav Gupta')
  field('Track name', 'AI')
  field('Project / Registration ID', 'SNH-6LB9DYSW', { mono: true, gap: 0.02 })
  T(s, 'Registration ID from the official SNH confirmation, which lists no separate Project ID.', { x: tx, y, w: tw, h: 0.4, fontSize: 12, color: MUTED })
  y += 0.52
  field('Project title', 'CausalTwin — Causal Intelligence Console', { size: 17, h: 0.62 })
  field('Mapped problem statement', 'SNH-AI-01', { mono: true, color: CYAN, gap: 0.0 })
  T(s, 'CausalTwin: AI That Discovers Why a System Is Failing', { x: tx, y: y + 0.02, w: tw, h: 0.48, fontSize: 14, color: SOFT })
  T(s, [
    { text: 'Live   ', options: { color: MUTED } }, { text: 'causal-twin.onrender.com', options: { color: CYAN, hyperlink: { url: LIVE } } }, { text: '\n', options: { breakLine: true } },
    { text: 'Code  ', options: { color: MUTED } }, { text: 'github.com/arnavgupta2004/Casual-Twin', options: { color: CYAN, hyperlink: { url: CODE } } },
  ], { x: X, y: 6.4, w: Wc, h: 0.56, fontSize: 13, lineSpacingMultiple: 1.05 })
  T(s, FOOT, { x: M, y: 7.02, w: 6, h: 0.3, fontSize: 11, color: MUTED, valign: 'middle' })
  notes(s)
}

// ================================================================ 2. PROBLEM — the wrong fix
{
  const s = addSlide('CT_CONTENT', SEC[1])
  kicker(s, '02', 'PROBLEM & CONTEXT')
  s.addText('The obvious fix can make the system worse', { placeholder: 'title' })
  box(s, M, 1.78, 5.85, 4.95)
  label(s, 'Official problem statement  ·  SNH-AI-01', M + 0.3, 1.98, 5.3, CYAN, { size: 12 })
  T(s, '"Industrial systems generate large volumes of multivariate time-series and operational event data. Conventional predictive maintenance systems can identify abnormal patterns and estimate equipment failure probabilities, but often struggle to distinguish correlation from causation. Consequently, they cannot reliably determine which operational variables are responsible for failures or which interventions would actually mitigate them. There is a need for an intelligent causal diagnosis system that discovers potential causal relationships, evaluates intervention effects and recommends evidence-supported actions to prevent or reduce system failures."',
    { x: M + 0.3, y: 2.38, w: 5.25, h: 4.2, fontSize: 15, color: SOFT, lineSpacingMultiple: 1.12 })
  // the wrong fix as a flow
  const X = 6.8, Wc = W - X - M
  box(s, X, 1.78, 2.45, 0.66, { fill: AMBER_BG, line: AMBER })
  T(s, 'Cooling blockage', { x: X, y: 1.78, w: 2.45, h: 0.66, fontSize: 17, bold: true, color: AMBER, align: 'center', valign: 'middle' })
  arrow(s, X + 2.5, 2.11, 0.4, SOFT)
  box(s, X + 2.96, 1.78, Wc - 2.96, 0.66, { fill: RED_BG, line: RED })
  T(s, 'Force coolant to 100%', { x: X + 2.96, y: 1.78, w: Wc - 2.96, h: 0.66, fontSize: 17, bold: true, color: RED, align: 'center', valign: 'middle' })
  const rows = [
    ['Outlet temperature', '55.4 → 51.2 °C', '↓ falls', CYAN],
    ['Coolant pressure', '2.91 → 4.28 bar', '↑ above 3.0 bar', RED],
    ['Failure risk', '0.433 → 0.647', '↑ rises by 0.214', RED],
  ]
  rows.forEach(([k, v, verdict, c], i) => {
    const y = 2.68 + i * 1.18
    box(s, X, y, Wc, 1.05, { fill: c === RED ? RED_BG : PANEL, line: c === RED ? RED_LN : LINE })
    label(s, k, X + 0.28, y + 0.14, 3.2, MUTED, { size: 12 })
    T(s, v, { x: X + 0.28, y: y + 0.44, w: 3.6, h: 0.5, fontSize: 26, bold: true, color: TEXT, mono: true })
    T(s, verdict, { x: X + 3.75, y: y + 0.2, w: Wc - 3.95, h: 0.7, fontSize: 17, bold: true, color: c, align: 'right', valign: 'middle' })
  })
  T(s, 'Window means, 400 paired episodes. 3.0 bar is a synthetic-model reference, not a certified safety limit.', { x: X, y: 6.25, w: Wc, h: 0.5, fontSize: 12, color: MUTED })
  notes(s)
}

// ================================================================ 3. PROBLEM — stakeholders + mapped challenge
{
  const s = addSlide('CT_CONTENT', SEC[1])
  kicker(s, '02', 'PROBLEM & CONTEXT')
  s.addText('Built for the people who choose the intervention', { placeholder: 'title' })
  const users = [
    ['Reliability engineers', 'What is driving this failure?'],
    ['Predictive maintenance engineers', 'What will this action actually change?'],
    ['Plant operations teams', 'Is this action safe in today\'s condition?'],
    ['Maintenance planners', 'Which corrective action comes first?'],
    ['Industrial AI and monitoring teams', 'Is the evidence auditable?'],
  ]
  const cw = 6.75, ch = 0.88, g = 0.13
  users.forEach(([n, q], i) => {
    const y = 1.78 + i * (ch + g)
    box(s, M, y, cw, ch)
    circleNum(s, i + 1, M + 0.25, y + 0.2, 0.48)
    T(s, n, { x: M + 0.98, y: y + 0.1, w: cw - 1.2, h: 0.36, fontSize: 19, bold: true })
    T(s, q, { x: M + 0.98, y: y + 0.47, w: cw - 1.2, h: 0.34, fontSize: 17, color: SOFT })
  })
  const X = 7.7, Wc = W - X - M
  box(s, X, 1.78, Wc, 4.92)
  label(s, 'Mapped hackathon challenge', X + 0.35, 2.0, Wc - 0.7, CYAN, { size: 12 })
  T(s, 'SNH-AI-01', { x: X + 0.35, y: 2.35, w: Wc - 0.7, h: 0.65, fontSize: 38, bold: true, color: CYAN, mono: true })
  T(s, 'CausalTwin: AI That Discovers Why a System Is Failing', { x: X + 0.35, y: 3.05, w: Wc - 0.7, h: 0.75, fontSize: 18, bold: true })
  const map = [['Discover', 'PCMCI+ causal discovery'], ['Evaluate', 'Paired do() experiments'], ['Recommend', 'Scenario-aware decisions']]
  map.forEach(([v, how], i) => {
    const y = 4.02 + i * 0.86
    s.addShape(pres.shapes.LINE, { x: X + 0.35, y: y - 0.1, w: Wc - 0.7, h: 0, line: { color: LINE, width: 0.75 } })
    T(s, v, { x: X + 0.35, y, w: Wc - 0.7, h: 0.34, fontSize: 18, bold: true, color: CYAN })
    T(s, how, { x: X + 0.35, y: y + 0.36, w: Wc - 0.7, h: 0.34, fontSize: 17, color: TEXT })
  })
  notes(s)
}

// ================================================================ 4. SOLUTION — five-phase pipeline
{
  const s = addSlide('CT_CONTENT', SEC[2])
  kicker(s, '03', 'SOLUTION OVERVIEW')
  s.addText('Five phases, one causal pipeline', { placeholder: 'title' })
  const P = [
    ['Structural causal twin', ['16 variables, 5 scenarios', 'Nonlinear equations and feedback', 'Paired intervention foundation'], 'The system under study'],
    ['Causal discovery', ['Observed telemetry', 'PCMCI+ and baselines', 'Candidate causal graph'], 'Hypotheses from data'],
    ['Interventional evidence', ['Paired do() experiments', 'Shared exogenous noise', 'Total effects and uncertainty'], 'What actions really do'],
    ['Optimization', ['Seven tested actions', 'Independent confirmation', 'Scenario-aware decisions'], 'Cautious decisions'],
    ['Console', ['FastAPI', 'React / TypeScript', 'Evidence and explanations'], 'Inspectable evidence'],
  ]
  const bw = 2.2, gap = (CW - 5 * bw) / 4, y0 = 1.8, bh = 3.92, pd = 0.16
  P.forEach(([name, items, line], i) => {
    const x = M + i * (bw + gap)
    box(s, x, y0, bw, bh, { line: i === 2 ? CYAN : LINE, lw: i === 2 ? 1.25 : 0.75 })
    T(s, 'PHASE ' + (i + 1), { x: x + pd, y: y0 + 0.2, w: bw - 2 * pd, h: 0.28, fontSize: 13, bold: true, color: CYAN, charSpacing: 2 })
    T(s, name, { x: x + pd, y: y0 + 0.52, w: bw - 2 * pd, h: 0.8, fontSize: 18, bold: true })
    s.addShape(pres.shapes.LINE, { x: x + pd, y: y0 + 1.42, w: bw - 2 * pd, h: 0, line: { color: LINE, width: 0.75 } })
    T(s, items.map((t, k) => ({ text: t, options: { breakLine: k < items.length - 1 } })), { x: x + pd, y: y0 + 1.6, w: bw - 2 * pd, h: 2.25, fontSize: 16, color: SOFT, paraSpaceAfter: 9, valign: 'top' })
    T(s, line, { x: x - gap / 2, y: y0 + bh + 0.14, w: bw + gap, h: 0.36, fontSize: 15, italic: true, color: CYAN, align: 'center' })
    if (i < 4) arrow(s, x + bw + 0.04, y0 + bh / 2, gap - 0.08, CYAN, { width: 2.5 })
  })
  T(s, 'Phases 2–4 run offline and save an evidence package. The API serves decisions from it; the console only displays them.', { x: M, y: 6.5, w: CW, h: 0.4, fontSize: 14, color: MUTED })
  notes(s)
}

// ================================================================ 5. SOLUTION — what was built
{
  const s = addSlide('CT_CONTENT', SEC[2])
  kicker(s, '03', 'SOLUTION OVERVIEW')
  s.addText('What was built, and how it is verified', { placeholder: 'title' })
  const G = [
    ['Simulation & statistics', 'Python · NumPy · pandas · SciPy'],
    ['Causal discovery', 'Tigramite (PCMCI+) · causal-learn · scikit-learn · dcor'],
    ['Backend & decision engine', 'FastAPI · Pydantic · Uvicorn · pytest'],
    ['Frontend & deployment', 'React 19 · TypeScript · Vite · Tailwind CSS · Recharts · Vitest · Render'],
  ]
  label(s, 'Technology', M, 1.8, 5.6, CYAN, { size: 12 })
  G.forEach(([k, v], i) => {
    const y = 2.2 + i * 1.13
    box(s, M, y, 5.65, 1.0)
    T(s, k, { x: M + 0.25, y: y + 0.12, w: 5.2, h: 0.32, fontSize: 15, bold: true, color: CYAN })
    T(s, v, { x: M + 0.25, y: y + 0.45, w: 5.2, h: 0.5, fontSize: 16, color: TEXT })
  })
  const K = [
    ['16', 'variables in the structural causal model', CYAN],
    ['180,000', 'time points, 250 episodes for discovery', CYAN],
    ['7,280', 'intervention-response cells per view', CYAN],
    ['33 / 35', 'optimizer cells confirmed on new episodes', GREEN],
    ['302', 'backend tests', TEXT],
    ['53', 'frontend tests', TEXT],
    ['8 / 8', 'checks pass on the live deployment', GREEN],
  ]
  const X = 6.6, tw = (W - M - X - 0.18) / 2, th = 1.08, tg = 0.14
  label(s, 'Implementation in numbers', X, 1.8, 6, CYAN, { size: 12 })
  K.forEach(([v, l, c], i) => {
    const x = X + (i % 2) * (tw + 0.18), y = 2.2 + Math.floor(i / 2) * (th + tg)
    box(s, x, y, tw, th)
    T(s, v, { x: x + 0.22, y: y + 0.1, w: tw - 0.4, h: 0.52, fontSize: 30, bold: true, color: c, mono: true })
    T(s, l, { x: x + 0.22, y: y + 0.62, w: tw - 0.4, h: 0.4, fontSize: 14, color: SOFT })
  })
  const nx = X + tw + 0.18, ny = 2.2 + 3 * (th + tg)
  T(s, 'Test counts are software evidence, not model accuracy.', { x: nx + 0.1, y: ny + 0.12, w: tw - 0.2, h: th - 0.2, fontSize: 15, italic: true, color: AMBER, valign: 'middle' })
  notes(s)
}

// ================================================================ 6. AI — correlation vs intervention
{
  const s = addSlide('CT_CONTENT', SEC[3])
  kicker(s, '04', 'TRACK-SPECIFIC GUIDANCE  ·  AI')
  s.addText('Correlation does not tell us what an intervention will do', { placeholder: 'title' })
  // feedback loop diagram
  const DX = M, DW = 6.05, DY = 1.78, DH = 3.75
  box(s, DX, DY, DW, DH)
  label(s, 'The feedback loop', DX + 0.3, DY + 0.2, 5, MUTED, { size: 12 })
  const nw = 2.3, nh = 0.78, ny = DY + 1.45
  const ax = DX + 0.3, bx = DX + DW - 0.3 - nw
  box(s, ax, ny, nw, nh, { fill: '0F2A3A', line: CYAN, lw: 1.25 })
  T(s, 'coolant_command', { x: ax, y: ny, w: nw, h: nh, fontSize: 14, bold: true, color: CYAN, mono: true, align: 'center', valign: 'middle' })
  box(s, bx, ny, nw, nh, { fill: AMBER_BG, line: AMBER, lw: 1.25 })
  T(s, 'outlet_temperature', { x: bx, y: ny, w: nw, h: nh, fontSize: 14, bold: true, color: AMBER, mono: true, align: 'center', valign: 'middle' })
  const gx = ax + nw + 0.06, gw = bx - gx - 0.06
  arrow(s, gx, ny + 0.24, gw, GREEN, { width: 2.5 })
  arrow(s, gx, ny + 0.56, gw, AMBER, { width: 2.5, back: true })
  T(s, 'more coolant → cooler', { x: DX + 0.3, y: ny - 0.55, w: DW - 0.6, h: 0.36, fontSize: 16, bold: true, color: GREEN, align: 'center' })
  T(s, 'hotter → controller raises the command', { x: DX + 0.3, y: ny + nh + 0.2, w: DW - 0.6, h: 0.36, fontSize: 16, bold: true, color: AMBER, align: 'center' })
  T(s, 'In observed data the loop makes both rise together.', { x: DX + 0.3, y: DY + DH - 0.68, w: DW - 0.6, h: 0.5, fontSize: 16, color: SOFT, align: 'center' })
  // the two numbers
  const X = 6.9, Wc = W - X - M
  box(s, X, 1.78, Wc, 1.8)
  label(s, 'Observed', X + 0.3, 1.95, 3, SOFT, { size: 13 })
  T(s, 'ρ = +0.98', { x: X + 0.3, y: 2.3, w: 3.1, h: 0.95, fontSize: 50, bold: true, color: TEXT })
  T(s, 'Spearman, pooled telemetry: they rise together', { x: X + 3.45, y: 2.35, w: Wc - 3.7, h: 0.95, fontSize: 16, color: SOFT, valign: 'middle' })
  box(s, X, 3.73, Wc, 1.8, { fill: '0C1C26', line: CYAN, lw: 1.25 })
  label(s, 'Intervened  ·  do(coolant_command)', X + 0.3, 3.9, Wc - 0.6, CYAN, { size: 13 })
  T(s, '−22.4 °C', { x: X + 0.3, y: 4.25, w: 3.1, h: 0.95, fontSize: 50, bold: true, color: CYAN })
  T(s, 'per unit forced. Opposite sign: it cools.', { x: X + 3.45, y: 4.3, w: Wc - 3.7, h: 0.95, fontSize: 16, color: SOFT, valign: 'middle' })
  T(s, '95% CI [−23.1, −21.6] · sustained effect, 30 paired episodes', { x: X, y: 5.6, w: Wc, h: 0.3, fontSize: 12, color: MUTED })
  // the five stages
  const st = ['Structural model', 'Discovery', 'Intervention', 'Uncertainty', 'Optimization']
  const sw = 2.13, sg = (CW - 5 * sw) / 4, sy = 6.1
  st.forEach((t, i) => {
    const x = M + i * (sw + sg)
    box(s, x, sy, sw, 0.6, { fill: PANEL2, line: i === 2 ? CYAN : LINE })
    T(s, t, { x, y: sy, w: sw, h: 0.6, fontSize: 16, bold: true, color: i === 2 ? CYAN : TEXT, align: 'center', valign: 'middle' })
    if (i < 4) arrow(s, x + sw + 0.04, sy + 0.3, sg - 0.08, MUTED, { width: 1.5 })
  })
  notes(s)
}

// ================================================================ 7. AI — six components
{
  const s = addSlide('CT_CONTENT', SEC[3])
  kicker(s, '04', 'TRACK-SPECIFIC GUIDANCE  ·  AI')
  s.addText('Six AI components, each with a measured result', { placeholder: 'title' })
  const C6 = [
    ['Structural causal model', 'The system under study', '16 · 5', 'variables · scenarios', 'Ground truth used only to evaluate', CYAN],
    ['Observational discovery', 'Hypotheses from telemetry', '0.55 / 0.89', 'lag-0 precision / recall · SHD 71', 'Hypotheses, not proof', AMBER],
    ['Interventional response', 'What forcing a variable does', '7,280', 'response cells per view', 'Total effects, 1,000 bootstrap reps', CYAN],
    ['Intervention edge audit', 'Tests each discovered edge', '43 / 131', 'tests supported · 96 candidates', 'Support is not proof of a direct edge', CYAN],
    ['Reliability-aware engine', 'Screen, then confirm', '33 / 35', 'cells confirmed on 400 new episodes', 'Confirmation uses independent episodes', GREEN],
    ['Optimizer', 'Known, robust or weighted', '16 / 16', 'beneficial in reference · regret ≤ 0.0007', 'Validated against the synthetic model', GREEN],
  ]
  const cw = (CW - 2 * 0.18) / 3, ch = 2.42, gy = 0.16
  C6.forEach(([t, fn, v, l, q, c], i) => {
    const x = M + (i % 3) * (cw + 0.18), y = 1.78 + Math.floor(i / 3) * (ch + gy)
    box(s, x, y, cw, ch)
    T(s, (i + 1) + '  ' + t, { x: x + 0.25, y: y + 0.18, w: cw - 0.5, h: 0.36, fontSize: 19, bold: true })
    T(s, fn, { x: x + 0.25, y: y + 0.56, w: cw - 0.5, h: 0.32, fontSize: 16, color: c })
    T(s, v, { x: x + 0.25, y: y + 0.98, w: cw - 0.5, h: 0.58, fontSize: 32, bold: true, mono: true })
    T(s, l, { x: x + 0.25, y: y + 1.57, w: cw - 0.5, h: 0.3, fontSize: 14, color: SOFT })
    s.addShape(pres.shapes.LINE, { x: x + 0.25, y: y + 1.95, w: cw - 0.5, h: 0, line: { color: LINE, width: 0.75 } })
    T(s, q, { x: x + 0.25, y: y + 2.02, w: cw - 0.5, h: 0.3, fontSize: 13, italic: true, color: MUTED })
  })
  notes(s)
}

// ================================================================ 8. IMPACT — the contrast chart
{
  const s = addSlide('CT_CONTENT', SEC[4])
  kicker(s, '05', 'IMPACT & DEMO SUMMARY')
  s.addText('Same symptom, opposite outcomes', { placeholder: 'title' })
  const acts = [
    ['Clean heat exchanger   +0.422', 0.4216], ['Reduce load to 50%   +0.069', 0.0687], ['Reduce load to 65%   +0.002', 0.0020], ['Replace bearing   +0.001', 0.0013],
    ['Replace coolant pump   +0.00005', 0.000053], ['Force coolant to 90%   −0.066', -0.0656], ['Force coolant to 100%   −0.214', -0.2137],
  ].reverse()
  box(s, M, 1.78, 7.05, 4.95)
  T(s, 'All seven tested actions under cooling blockage', { x: M + 0.3, y: 1.95, w: 6.5, h: 0.36, fontSize: 17, bold: true })
  T(s, 'ARR (probability units) · 400 paired confirmation episodes each', { x: M + 0.3, y: 2.32, w: 6.5, h: 0.3, fontSize: 13, color: MUTED })
  s.addChart(pres.charts.BAR, [
    { name: 'Beneficial', labels: acts.map((a) => a[0]), values: acts.map((a) => (a[1] > 0 ? a[1] : 0)) },
    { name: 'Harmful', labels: acts.map((a) => a[0]), values: acts.map((a) => (a[1] < 0 ? a[1] : 0)) },
  ], {
    x: M + 0.1, y: 2.7, w: 6.85, h: 3.95, barDir: 'bar', barGrouping: 'stacked', barGapWidthPct: 45,
    chartColors: [GREEN, RED], showLegend: false, showValue: false,
    catAxisLabelPos: 'low', catAxisLabelColor: TEXT, catAxisLabelFontSize: 14, catAxisLabelFontFace: SANS, catAxisLineShow: false,
    valAxisLabelColor: MUTED, valAxisLabelFontSize: 12, valAxisLabelFontFace: SANS, valAxisMinVal: -0.3, valAxisMaxVal: 0.5, valAxisMajorUnit: 0.1,
    valAxisLabelFormatCode: '+0.0;−0.0;0', valGridLine: { color: '1C2633', size: 0.75 }, catGridLine: { style: 'none' }, plotArea: { fill: { color: PANEL } },
    altText: 'Bar chart of estimated absolute risk reduction for the seven tested actions under cooling blockage',
  })
  const X = 7.95, Wc = W - X - M
  const hero = (y, name, v, sub, status, c, bg, ln) => {
    box(s, X, y, Wc, 2.3, { fill: bg, line: ln })
    T(s, name, { x: X + 0.3, y: y + 0.2, w: Wc - 0.6, h: 0.3, fontSize: 15, bold: true, color: c, mono: true })
    T(s, v, { x: X + 0.3, y: y + 0.5, w: Wc - 0.6, h: 0.95, fontSize: 58, bold: true, color: c, mono: true })
    T(s, sub, { x: X + 0.3, y: y + 1.45, w: Wc - 0.6, h: 0.32, fontSize: 17, color: TEXT })
    pill(s, status, X + 0.3, y + 1.83, status.length * 0.115 + 0.4, c === GREEN ? AMBER : RED, { size: 13, mono: true, h: 0.34 })
  }
  hero(1.78, 'CLEAN_EXCHANGER', '+0.422', 'decision lower bound +0.385', 'CONDITIONAL_RECOMMENDATION', GREEN, GREEN_BG, GREEN_LN)
  hero(4.24, 'COOLANT_COMMAND_100', '−0.214', 'pressure 2.91 → 4.28 bar', 'REJECTED_HARMFUL', RED, RED_BG, RED_LN)
  T(s, 'Synthetic-model results; no savings are claimed.', { x: X, y: 6.62, w: Wc, h: 0.3, fontSize: 12, color: MUTED })
  notes(s)
}

// ================================================================ 9. DIFFERENTIATORS + LIMITS
{
  const s = addSlide('CT_CONTENT', SEC[4])
  kicker(s, '05', 'IMPACT & DEMO SUMMARY')
  s.addText('What sets it apart, and what it does not claim', { placeholder: 'title' })
  label(s, 'Implemented differentiators', M, 1.8, 6, CYAN, { size: 12 })
  const PIL = [
    ['Structural causal modelling', 'A known ground truth to test against'],
    ['Intervention-based evidence', 'Paired do() experiments, not correlation'],
    ['Uncertainty-aware optimization', 'Conservative bounds; harm is rejected'],
    ['Auditable recommendations', 'A reasoning trace for every decision'],
  ]
  const pw = 2.95, ph = 2.2, pg = 0.16
  PIL.forEach(([t, d], i) => {
    const x = M + (i % 2) * (pw + pg), y = 2.18 + Math.floor(i / 2) * (ph + pg)
    box(s, x, y, pw, ph)
    T(s, '0' + (i + 1), { x: x + 0.25, y: y + 0.22, w: 1, h: 0.4, fontSize: 20, bold: true, color: CYAN, mono: true })
    T(s, t, { x: x + 0.25, y: y + 0.7, w: pw - 0.5, h: 0.75, fontSize: 19, bold: true })
    T(s, d, { x: x + 0.25, y: y + 1.45, w: pw - 0.5, h: 0.65, fontSize: 15, color: SOFT })
  })
  const X = 6.95, Wc = W - X - M
  box(s, X, 1.78, Wc, 4.1, { fill: AMBER_BG, line: AMBER_LN })
  label(s, 'Honest limits', X + 0.3, 1.97, 5, AMBER, { size: 12 })
  const LIM = [
    ['Synthetic model; no plant validation', 'No real costs or certified safety limits supplied'],
    ['Operator-supplied scenario probabilities', 'Scenario diagnosis is not automated'],
    ['Seven tested actions, not exhaustive', 'Best of the tested templates, not globally optimal'],
    ['Uncertainty only partly captured', 'Intervals miss some model uncertainty; 2× widening is heuristic; discovery has false positives'],
  ]
  LIM.forEach(([h, d], i) => {
    const y = 2.36 + i * 0.86
    T(s, h, { x: X + 0.3, y, w: Wc - 0.6, h: 0.32, fontSize: 17, bold: true, color: TEXT })
    T(s, d, { x: X + 0.3, y: y + 0.33, w: Wc - 0.6, h: 0.48, fontSize: 13, color: SOFT })
  })
  box(s, X, 6.0, Wc, 0.73, { fill: PANEL2, line: LINE })
  label(s, 'Not yet implemented  ·  future work', X + 0.3, 6.08, Wc - 0.6, MUTED, { size: 11 })
  T(s, 'Real-telemetry validation · automated diagnosis · costs', { x: X + 0.3, y: 6.36, w: Wc - 0.5, h: 0.3, fontSize: 14, color: SOFT })
  notes(s)
}

// ================================================================ 10. DEMO
{
  const s = addSlide('CT_CONTENT', SEC[4])
  kicker(s, '05', 'IMPACT & DEMO SUMMARY')
  s.addText('Demo: four steps in the live console', { placeholder: 'title' })
  const steps = ['Select cooling blockage', 'Run the causal recommendation', 'Compare beneficial and harmful interventions', 'Inspect the evidence and uncertainty']
  steps.forEach((t, i) => {
    const y = 1.8 + i * 0.8
    circleNum(s, i + 1, M, y + 0.05, 0.5, i === 2 ? RED : CYAN, i === 2 ? '2A1214' : '0F2A3A')
    T(s, t, { x: M + 0.72, y, w: 4.5, h: 0.62, fontSize: 19, color: TEXT, valign: 'middle' })
  })
  box(s, M, 5.1, 5.2, 0.82, { fill: GREEN_BG, line: GREEN_LN })
  label(s, 'Selected in the live console', M + 0.25, 5.18, 4.8, GREEN, { size: 11 })
  T(s, 'CLEAN_EXCHANGER · +0.4216 · LB +0.3851', { x: M + 0.25, y: 5.48, w: 4.85, h: 0.36, fontSize: 16, bold: true, color: TEXT, mono: true })
  T(s, [
    { text: 'Live  ', options: { color: MUTED } }, { text: LIVE, options: { color: CYAN, hyperlink: { url: LIVE } } }, { text: '\n', options: { breakLine: true } },
    { text: 'Code  ', options: { color: MUTED } }, { text: CODE, options: { color: CYAN, hyperlink: { url: CODE } } },
  ], { x: M, y: 6.12, w: 5.4, h: 0.6, fontSize: 13, lineSpacingMultiple: 1.1 })
  const ih = 4.82, iw = ih * 1460 / 1090, X = W - M - iw
  s.addImage({ path: UI('known_alternatives_wide.png'), x: X, y: 1.78, w: iw, h: ih, altText: 'Live console ranked alternatives table: clean heat exchanger selected; forced coolant 90% and 100% rejected as harmful in cooling blockage' })
  s.addShape(pres.shapes.RECTANGLE, { x: X, y: 1.78, w: iw, h: ih, fill: { type: 'none' }, line: { color: LINE, width: 0.75 } })
  T(s, 'Screenshot of the live console (ranked alternatives, cropped)', { x: X, y: 1.78 + ih + 0.06, w: iw, h: 0.28, fontSize: 12, color: MUTED })
  notes(s)
}

// ================================================================ 11–12. AI CHECKLIST
const tblOpts = (colW, y) => ({ x: M, y, w: CW, colW, fontFace: SANS, fontSize: 16, color: TEXT, valign: 'middle', border: { type: 'solid', pt: 0.75, color: LINE }, fill: { color: PANEL }, margin: [0.08, 0.14, 0.08, 0.14] })
const hdr = (t, o = {}) => ({ text: t, options: { bold: true, color: CYAN, fill: { color: '0D1822' }, fontSize: 14, ...o } })
const item = (t) => ({ text: t, options: { bold: true, fontSize: 16 } })
const stat = (t, c) => ({ text: t, options: { bold: true, color: c, fontSize: 16 } })
const det = (t) => ({ text: t, options: { color: SOFT, fontSize: 15 } })
{
  const s = addSlide('CT_CONTENT', SEC[5])
  kicker(s, 'AI', 'TRACK CHECKLIST  ·  1 / 2')
  s.addText('Models, provider, data and training', { placeholder: 'title' })
  const rows = [
    [hdr('Item'), hdr('Status'), hdr('Details')],
    [item('A  Models used'), stat('Implemented', GREEN), det('Structural causal model · PCMCI+ with ParCorr and GPDC · PC / GES baselines · paired intervention estimators · scenario-aware optimizer. No trained neural model.')],
    [item('B  Model / provider'), stat('None', AMBER), det('No foundation LLM or external generative-AI provider in the runtime pipeline.')],
    [item('C  Dataset(s)'), stat('Synthetic', AMBER), det('Synthetic industrial telemetry from the model; no real plant data. Discovery: 250 episodes, 180,000 time points.')],
    [item('D  Fine-tuning'), stat('Not applicable', MUTED), det('Nothing was fine-tuned.')],
    [item('E  Training time'), stat('Not applicable', MUTED), det('No neural model training. Experiment runtimes (local CPU): Phase 3 37.3 s · optimizer 15.3 s · validation 24.5 s.')],
  ]
  s.addTable(rows, { ...tblOpts([2.55, 1.85, CW - 4.4], 1.8), rowH: [0.45, 0.85, 0.6, 0.85, 0.5, 0.85] })
  T(s, 'Each phase draws its own episodes; sizes are per experiment and not summed (full breakdown in the speaker notes).', { x: M, y: 6.3, w: CW, h: 0.32, fontSize: 13, color: MUTED })
  notes(s)
}
{
  const s = addSlide('CT_CONTENT', SEC[5])
  kicker(s, 'AI', 'TRACK CHECKLIST  ·  2 / 2')
  s.addText('Tokens, latency, hardware and pipeline type', { placeholder: 'title' })
  const rows = [
    [hdr('Item'), hdr('Status'), hdr('Details')],
    [item('F  Token usage'), stat('Not applicable', MUTED), det('No LLM inference: 0 tokens per recommendation.')],
    [item('G  End-to-end latency'), stat('Observed', GREEN), det('Single-request timings from two smoke-test runs (below). Not a benchmark or guarantee.')],
    [item('H  GPU + memory'), stat('CPU only', AMBER), det('No GPU or VRAM. ~157 MB peak API memory (measured locally).')],
    [item('I  Embeddings / vector DB'), stat('Not implemented', MUTED), det('No embedding pipeline or vector database.')],
    [item('J  RAG / agent / multimodal'), stat('Not implemented', MUTED), det('No RAG, agents or multimodal pipeline.')],
  ]
  s.addTable(rows, { ...tblOpts([3.35, 2.3, CW - 5.65], 1.72), rowH: [0.42, 0.48, 0.7, 0.6, 0.48, 0.48] })
  const cols = ['Health', 'Scenarios', 'Actions', 'Known', 'Robust', 'Weighted', 'Telemetry']
  const run = (name, v) => [{ text: name, options: { bold: true, fontSize: 15 } }, ...v.map((x) => ({ text: x, options: { align: 'center', fontFace: MONO, fontSize: 17 } }))]
  s.addTable([
    [hdr('Request time (s)'), ...cols.map((c) => hdr(c, { align: 'center' }))],
    run('Earlier run', ['0.91', '0.50', '0.54', '0.96', '1.03', '0.48', '2.36']),
    run('Re-run, 5 Dec 2026', ['3.05', '0.97', '4.42', '1.33', '0.71', '1.00', '4.96']),
  ], { ...tblOpts([2.75, ...Array(7).fill((CW - 2.75) / 7)], 5.25), rowH: [0.42, 0.44, 0.44] })
  T(s, 'One request each, client-side, incl. network. Free Render tier: about 1 min cold start after inactivity.', { x: M, y: 6.66, w: CW, h: 0.32, fontSize: 13, color: MUTED })
  notes(s)
}

if (sn !== NOTES.length) throw new Error(`notes used ${sn} of ${NOTES.length}`)
pres.writeFile({ fileName: OUT }).then(() => console.log('wrote ' + OUT))
