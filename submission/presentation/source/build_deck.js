// Builds the SNH'26 submission deck for CausalTwin as an editable PowerPoint.
//   node build_deck.js <out.pptx>
// Every number on a slide is listed with its source in ../claim_audit.md. Speaker notes come from NOTES below and
// are also written to ../presenter_notes.md by write_docs.js, so slides and notes cannot drift apart.
const pptxgen = require('pptxgenjs')
const path = require('path')
const { NOTES } = require('./notes')

const OUT = process.argv[2] || path.join(__dirname, '..', 'CausalTwin_SNH26_Presentation.pptx')
const UI = (f) => path.join(__dirname, 'ui', f)

// ---------------------------------------------------------------- design tokens (match the console and the film)
const BG = '0B0F14', PANEL = '111820', PANEL2 = '0E141B', LINE = '233041', TEXT = 'E6EDF3', SOFT = 'B4C0CE', MUTED = '8593A6'
const CYAN = '38BDF8', BLUE = '3B82F6', AMBER = 'F5B942', RED = 'F26464', GREEN = '34D399'
const SANS = 'Arial', MONO = 'Consolas'
const W = 13.333, M = 0.6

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
    { text: { text: FOOT, options: { x: M, y: 7.02, w: 6, h: 0.3, fontFace: SANS, fontSize: 10, color: MUTED, margin: 0, valign: 'middle' } } },
    { text: { text: 'All results: synthetic structural causal model, not real-equipment data', options: { x: 6.2, y: 7.02, w: 6.0, h: 0.3, fontFace: SANS, fontSize: 10, color: MUTED, margin: 0, align: 'right', valign: 'middle' } } },
    { placeholder: { options: { name: 'title', type: 'title', x: M, y: 0.78, w: W - 2 * M, h: 0.75, fontFace: SANS, fontSize: 30, bold: true, color: TEXT, margin: 0, valign: 'top', align: 'left' }, text: '' } },
  ],
  slideNumber: { x: 12.33, y: 7.02, w: 0.4, h: 0.3, fontFace: SANS, fontSize: 10, color: MUTED, align: 'right' },
})
pres.defineSlideMaster({ title: 'CT_TITLE', background: { color: BG }, objects: [] })

// ---------------------------------------------------------------- helpers
function T(slide, text, o = {}) {
  slide.addText(text, { isTextBox: true, margin: 0, fontFace: o.mono ? MONO : SANS, color: TEXT, fontSize: 14, valign: 'top', ...o, mono: undefined })
}
function box(slide, x, y, w, h, o = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: o.r ?? 0.08, fill: { color: o.fill ?? PANEL }, line: { color: o.line ?? LINE, width: o.lw ?? 0.75 }, objectName: o.name })
}
function kicker(slide, n, name) {
  T(slide, [{ text: n + '  ', options: { color: CYAN, bold: true } }, { text: name, options: { color: SOFT, bold: true } }], { x: M, y: 0.42, w: 9, h: 0.3, fontSize: 12, charSpacing: 3 })
}
function pill(slide, text, x, y, color, o = {}) {
  const w = o.w ?? (0.22 + text.length * (o.size ?? 11) * 0.0085)
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: o.h ?? 0.3, rectRadius: 0.15, fill: { color: o.fill ?? PANEL2 }, line: { color, width: 0.75 } })
  T(slide, text, { x, y, w, h: o.h ?? 0.3, fontSize: o.size ?? 11, color, bold: true, align: 'center', valign: 'middle', mono: o.mono })
  return w
}
function img(slide, file, x, y, w, aspect, o = {}) {
  const h = w / aspect
  slide.addImage({ path: UI(file), x, y, w, h, altText: o.alt })
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.04, fill: { type: 'none' }, line: { color: LINE, width: 0.75 } })
  return h
}
function addSlide(master, section) { return pres.addSlide({ masterName: master, sectionTitle: section }) }
const SEC = ['01 Basic Information', '02 Problem & Context', '03 Solution Overview', '04 Track-Specific Guidance (AI)', '05 Impact & Demo Summary', 'AI Track Checklist']
SEC.forEach((s) => pres.addSection({ title: s }))
let sn = 0
function notes(slide) { slide.addNotes(NOTES[sn++].notes) }

// ================================================================ 1. BASIC INFORMATION (title slide)
{
  const s = addSlide('CT_TITLE', SEC[0])
  kicker(s, '01', 'BASIC INFORMATION')
  T(s, 'SNH\'26  —  BUILD. BREAK. INNOVATE.', { x: M, y: 0.8, w: 7, h: 0.35, fontSize: 13, color: MUTED, bold: true, charSpacing: 2 })
  T(s, 'CausalTwin', { x: M, y: 1.45, w: 6.6, h: 1.1, fontSize: 60, bold: true })
  T(s, 'Causal Intelligence Console', { x: M, y: 2.55, w: 6.6, h: 0.55, fontSize: 26, color: CYAN })
  T(s, 'Don\'t just predict the failure. Understand what changes it.', { x: M, y: 3.3, w: 6.5, h: 0.8, fontSize: 17, color: SOFT, italic: true })
  // the wrong fix, in two numbers
  box(s, M, 4.45, 3.0, 1.55, { fill: '0C1A17', line: '1E5B48' })
  T(s, '+0.422', { x: M + 0.25, y: 4.6, w: 2.6, h: 0.65, fontSize: 34, bold: true, color: GREEN, mono: true })
  T(s, 'Clean the heat exchanger\nconditional recommendation', { x: M + 0.25, y: 5.28, w: 2.7, h: 0.6, fontSize: 12, color: SOFT })
  box(s, M + 3.25, 4.45, 3.0, 1.55, { fill: '1E1012', line: '6B2A2E' })
  T(s, '−0.214', { x: M + 3.5, y: 4.6, w: 2.6, h: 0.65, fontSize: 34, bold: true, color: RED, mono: true })
  T(s, 'Force coolant to 100%\nrejected as harmful', { x: M + 3.5, y: 5.28, w: 2.7, h: 0.6, fontSize: 12, color: SOFT })
  T(s, 'Absolute reduction in modelled failure risk (probability units) under cooling blockage, 400 paired episodes. Synthetic model.', { x: M, y: 6.15, w: 6.3, h: 0.5, fontSize: 10.5, color: MUTED })
  // official fields
  const X = 7.35, Wc = W - X - M
  box(s, X, 1.45, Wc, 4.75)
  const rows = [
    ['Full Name', 'Arnav Gupta', TEXT],
    ['Track Name', 'AI', TEXT],
    ['Project ID', '[PROJECT ID — TO BE FILLED]', AMBER],
    ['Project Title', 'CausalTwin — Causal Intelligence Console', TEXT],
    ['Mapped Problem Statement', 'SNH-AI-01 — CausalTwin: AI That Discovers Why a System Is Failing', TEXT],
  ]
  let y = 1.7
  rows.forEach(([k, v, c], i) => {
    T(s, k.toUpperCase(), { x: X + 0.3, y, w: Wc - 0.6, h: 0.25, fontSize: 10.5, color: MUTED, bold: true, charSpacing: 2 })
    const h = v.length > 45 ? 0.62 : 0.36
    T(s, v, { x: X + 0.3, y: y + 0.27, w: Wc - 0.6, h, fontSize: 16, color: c, bold: i === 0 || i === 3 })
    y += 0.27 + h + 0.2
    if (i === 2) { T(s, 'Registration ID on the SNH confirmation: SNH-6LB9DYSW', { x: X + 0.3, y: y - 0.2, w: Wc - 0.6, h: 0.25, fontSize: 10.5, color: MUTED }); y += 0.12 }
  })
  T(s, [
    { text: 'Live: ', options: { color: MUTED } }, { text: 'causal-twin.onrender.com', options: { color: CYAN, hyperlink: { url: 'https://causal-twin.onrender.com' } } },
    { text: '\n', options: { breakLine: true } }, { text: 'Code: ', options: { color: MUTED } }, { text: 'github.com/arnavgupta2004/Casual-Twin', options: { color: CYAN, hyperlink: { url: 'https://github.com/arnavgupta2004/Casual-Twin' } } },
  ], { x: X, y: 6.3, w: Wc, h: 0.55, fontSize: 11.5 })
  T(s, FOOT, { x: M, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: MUTED, valign: 'middle' })
  notes(s)
}

// ================================================================ 2. PROBLEM — the wrong fix
{
  const s = addSlide('CT_CONTENT', SEC[1])
  kicker(s, '02', 'PROBLEM & CONTEXT')
  s.addText('Prediction flags failure. It cannot say which fix works', { placeholder: 'title' })
  box(s, M, 1.75, 6.15, 4.95)
  T(s, 'OFFICIAL PROBLEM STATEMENT  ·  SNH-AI-01', { x: M + 0.3, y: 1.95, w: 5.6, h: 0.25, fontSize: 10.5, color: CYAN, bold: true, charSpacing: 2 })
  T(s, '"Industrial systems generate large volumes of multivariate time-series and operational event data. Conventional predictive maintenance systems can identify abnormal patterns and estimate equipment failure probabilities, but often struggle to distinguish correlation from causation. Consequently, they cannot reliably determine which operational variables are responsible for failures or which interventions would actually mitigate them. There is a need for an intelligent causal diagnosis system that discovers potential causal relationships, evaluates intervention effects and recommends evidence-supported actions to prevent or reduce system failures."',
    { x: M + 0.3, y: 2.3, w: 5.6, h: 3.4, fontSize: 13.5, color: SOFT, lineSpacingMultiple: 1.12 })
  T(s, [{ text: 'Why it matters  ', options: { bold: true, color: TEXT } }, { text: 'An action can treat the symptom while worsening the mechanism. That wastes maintenance effort and can push a system further toward failure.', options: { color: SOFT } }],
    { x: M + 0.3, y: 5.8, w: 5.6, h: 0.8, fontSize: 13 })
  // the concrete case
  const X = 7.05, Wc = W - X - M
  T(s, 'THE WRONG FIX, IN THE MODEL', { x: X, y: 1.78, w: Wc, h: 0.25, fontSize: 10.5, color: AMBER, bold: true, charSpacing: 2 })
  T(s, [{ text: 'Cooling blockage. ', options: { bold: true, color: TEXT } }, { text: 'The outlet runs hot, so the obvious response is to force the coolant command to 100%.', options: { color: SOFT } }], { x: X, y: 2.1, w: Wc, h: 0.6, fontSize: 13.5 })
  const rowsW = [
    ['Outlet temperature', '55.4', '51.2 °C', 'cooler', CYAN],
    ['Coolant pressure', '2.91', '4.28 bar', 'above the 3.0 bar model reference', RED],
    ['Failure risk (model)', '0.433', '0.647', 'risk rises by 0.214', RED],
  ]
  rowsW.forEach(([k, a, b, note, c], i) => {
    const y = 2.85 + i * 1.08
    box(s, X, y, Wc, 0.95, { fill: PANEL })
    T(s, k.toUpperCase(), { x: X + 0.25, y: y + 0.1, w: 3, h: 0.22, fontSize: 10, color: MUTED, bold: true, charSpacing: 2 })
    T(s, [{ text: a + '  →  ', options: { color: SOFT } }, { text: b, options: { color: c, bold: true } }], { x: X + 0.25, y: y + 0.36, w: 3.2, h: 0.48, fontSize: 22, mono: true })
    T(s, note, { x: X + 3.35, y: y + 0.36, w: Wc - 3.55, h: 0.48, fontSize: 12.5, color: c, align: 'right', valign: 'middle' })
  })
  T(s, 'Window means over 400 paired episodes, do(coolant_command = 1.0) vs no intervention. The 3.0 bar line is a synthetic-model reference, not a certified safety limit.',
    { x: X, y: 6.12, w: Wc, h: 0.55, fontSize: 10.5, color: MUTED })
  notes(s)
}

// ================================================================ 3. PROBLEM — stakeholders + mapped challenge
{
  const s = addSlide('CT_CONTENT', SEC[1])
  kicker(s, '02', 'PROBLEM & CONTEXT')
  s.addText('Built for the people who must choose the intervention', { placeholder: 'title' })
  T(s, 'TARGET USERS / STAKEHOLDERS', { x: M, y: 1.78, w: 6, h: 0.25, fontSize: 10.5, color: CYAN, bold: true, charSpacing: 2 })
  const st = [
    ['Reliability engineers', 'Which variables drive the failure, and how sure is that?'],
    ['Predictive maintenance engineers', 'Move from an anomaly score to the effect of a specific action.'],
    ['Plant operations teams', 'Is this action safe in the condition the plant is in now?'],
    ['Maintenance planners', 'Compare corrective actions before committing crews and parts.'],
    ['Industrial AI and monitoring teams', 'Evidence that is auditable, uncertainty-aware and reproducible.'],
  ]
  st.forEach(([a, b], i) => {
    const y = 2.12 + i * 0.9
    box(s, M, y, 6.35, 0.78)
    s.addShape(pres.shapes.OVAL, { x: M + 0.2, y: y + 0.24, w: 0.3, h: 0.3, fill: { color: '0F2A3A' }, line: { color: CYAN, width: 0.75 } })
    T(s, String(i + 1), { x: M + 0.2, y: y + 0.24, w: 0.3, h: 0.3, fontSize: 11, bold: true, color: CYAN, align: 'center', valign: 'middle' })
    T(s, a, { x: M + 0.68, y: y + 0.1, w: 5.5, h: 0.3, fontSize: 14.5, bold: true })
    T(s, b, { x: M + 0.68, y: y + 0.42, w: 5.5, h: 0.3, fontSize: 12.5, color: SOFT })
  })
  const X = 7.3, Wc = W - X - M
  box(s, X, 1.75, Wc, 4.95, { fill: '0D1822', line: '1D3A52' })
  T(s, 'MAPPED HACKATHON CHALLENGE', { x: X + 0.3, y: 1.98, w: Wc - 0.6, h: 0.25, fontSize: 10.5, color: CYAN, bold: true, charSpacing: 2 })
  T(s, 'SNH-AI-01', { x: X + 0.3, y: 2.3, w: Wc - 0.6, h: 0.5, fontSize: 26, bold: true, mono: true, color: CYAN })
  T(s, 'CausalTwin: AI That Discovers Why a System Is Failing', { x: X + 0.3, y: 2.85, w: Wc - 0.6, h: 0.65, fontSize: 16, bold: true })
  const map = [
    ['Discovers potential causal relationships', 'PCMCI+ on telemetry, scored against the model\'s known graph'],
    ['Evaluates intervention effects', 'Paired do() experiments with shared noise and bootstrap intervals'],
    ['Recommends evidence-supported actions', 'Scenario-aware ranking on conservative decision bounds'],
  ]
  map.forEach(([a, b], i) => {
    const y = 3.7 + i * 0.95
    T(s, a, { x: X + 0.3, y, w: Wc - 0.6, h: 0.3, fontSize: 13, color: MUTED })
    T(s, [{ text: '→  ', options: { color: CYAN, bold: true } }, { text: b, options: { color: TEXT } }], { x: X + 0.3, y: y + 0.3, w: Wc - 0.6, h: 0.5, fontSize: 13.5 })
  })
  notes(s)
}

// ================================================================ 4. SOLUTION — architecture
{
  const s = addSlide('CT_CONTENT', SEC[2])
  kicker(s, '03', 'SOLUTION OVERVIEW')
  s.addText('Five phases: from structural model to decision console', { placeholder: 'title' })
  const P = [
    ['PHASE 1', 'Structural causal digital twin', '16 variables · 5 scenario contexts', 'Nonlinear structural equations, lag-1 dynamics, feedback controller, do() operator', 'Telemetry; ground-truth graph kept for evaluation only'],
    ['PHASE 2', 'Observational causal discovery', 'Observed telemetry only (14 variables)', 'PCMCI+ with ParCorr; GPDC diagnostic; PC and GES baselines; BH-FDR', 'Candidate graph, scored offline against ground truth'],
    ['PHASE 3', 'Interventional causal evidence', 'Simulator + Phase 2 candidate edges', 'Paired do() pulses and actions, shared exogenous noise, episode bootstrap', 'Total effects, edge audit, correlation vs intervention'],
    ['PHASE 4', 'Scenario-aware optimization', '7 action templates + no intervention', 'Screening → independent confirmation, envelopes, reliability rules', 'Evidence package; known, robust and weighted decisions'],
    ['PHASE 5', 'Causal Intelligence Console', 'FastAPI responses', 'React/TypeScript rendering; computes no effects itself', 'Rankings, evidence, warnings, traces, policy sandbox'],
  ]
  const cw = 2.25, gap = 0.218, y0 = 1.8, ch = 3.95
  P.forEach(([ph, name, inp, meth, out], i) => {
    const x = M + i * (cw + gap)
    box(s, x, y0, cw, ch, { fill: i === 4 ? '0D1822' : PANEL, line: i === 4 ? '1D3A52' : LINE })
    T(s, ph, { x: x + 0.18, y: y0 + 0.16, w: cw - 0.36, h: 0.22, fontSize: 10, color: CYAN, bold: true, charSpacing: 2 })
    T(s, name, { x: x + 0.18, y: y0 + 0.42, w: cw - 0.36, h: 0.62, fontSize: 14, bold: true })
    const lab = (t, yy, c) => T(s, t, { x: x + 0.18, y: yy, w: cw - 0.36, h: 0.2, fontSize: 9.5, color: c, bold: true, charSpacing: 1.5 })
    lab('INPUT', y0 + 1.12, MUTED); T(s, inp, { x: x + 0.18, y: y0 + 1.33, w: cw - 0.36, h: 0.5, fontSize: 11.5, color: SOFT })
    lab('METHOD', y0 + 1.9, MUTED); T(s, meth, { x: x + 0.18, y: y0 + 2.11, w: cw - 0.36, h: 0.85, fontSize: 11.5, color: SOFT })
    lab('OUTPUT', y0 + 3.0, GREEN); T(s, out, { x: x + 0.18, y: y0 + 3.21, w: cw - 0.36, h: 0.65, fontSize: 11.5, color: TEXT })
    if (i < 4) s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: x + cw + 0.04, y: y0 + ch / 2 - 0.07, w: 0.12, h: 0.14, fill: { color: CYAN }, line: { color: CYAN, width: 0 }, rotate: 0, flipH: false })
  })
  // where things run
  const R = [
    ['OFFLINE  ·  Python CLI', 'Phases 2–4 experiments run as scripts and write versioned artifacts to the repository'],
    ['RUNTIME  ·  FastAPI on Render', 'Simulator generates telemetry; the decision engine answers requests from the saved Phase 4 package'],
    ['BROWSER  ·  React console', 'Calls the API and shows only what it returns: no mock data, no client-side effect estimates'],
  ]
  R.forEach(([a, b], i) => {
    const x = M + i * 4.08, y = 5.95
    T(s, a, { x, y, w: 3.9, h: 0.25, fontSize: 10.5, color: AMBER, bold: true, charSpacing: 1.5 })
    T(s, b, { x, y: y + 0.27, w: 3.9, h: 0.6, fontSize: 11.5, color: SOFT })
  })
  notes(s)
}

// ================================================================ 5. SOLUTION — technologies + what was built
{
  const s = addSlide('CT_CONTENT', SEC[2])
  kicker(s, '03', 'SOLUTION OVERVIEW')
  s.addText('Built: a tested engine, an API and a deployed console', { placeholder: 'title' })
  T(s, 'KEY TECHNOLOGIES (VERIFIED IN THE REPOSITORY)', { x: M, y: 1.78, w: 5.6, h: 0.25, fontSize: 10.5, color: CYAN, bold: true, charSpacing: 2 })
  const tech = [
    ['Simulation & statistics', ['Python', 'NumPy', 'pandas', 'SciPy']],
    ['Causal discovery', ['Tigramite (PCMCI+, ParCorr, GPDC)', 'causal-learn (PC, GES)', 'scikit-learn', 'dcor']],
    ['API', ['FastAPI', 'Pydantic', 'Uvicorn']],
    ['Console', ['React 19', 'TypeScript', 'Vite', 'Tailwind CSS', 'Recharts']],
    ['Quality & deployment', ['pytest', 'Vitest', 'Render']],
  ]
  let y = 2.15
  tech.forEach(([g, items]) => {
    T(s, g, { x: M, y, w: 5.6, h: 0.25, fontSize: 12, color: MUTED, bold: true })
    let x = M; y += 0.3
    items.forEach((t) => {
      const w = 0.3 + t.length * 0.085
      if (x + w > M + 5.75) { x = M; y += 0.4 }
      pill(s, t, x, y, SOFT, { w, h: 0.32, size: 11.5, fill: PANEL })
      x += w + 0.12
    })
    y += 0.52
  })
  const X = 6.75, Wc = W - X - M
  T(s, 'BUILT DURING THE HACKATHON', { x: X, y: 1.78, w: Wc, h: 0.25, fontSize: 10.5, color: CYAN, bold: true, charSpacing: 2 })
  const built = [
    ['Simulator', '16-variable SCM, 5 scenarios, do() operator; ground truth generated from the code'],
    ['Discovery benchmark', '250 episodes · 180,000 time points, scored against the known graph'],
    ['Causal-evidence pipeline', '7,280-cell response matrix per view; 96 candidate edges audited'],
    ['Optimizer', '35 scenario × action cells; 33 re-run on 400 new episodes'],
    ['API + console', '5 endpoints; 5 screens incl. policy sandbox and telemetry'],
    ['Verification', '302 backend + 53 frontend tests; live smoke test 8/8'],
  ]
  built.forEach(([a, b], i) => {
    const yy = 2.12 + i * 0.76
    box(s, X, yy, Wc, 0.66)
    T(s, a, { x: X + 0.22, y: yy + 0.08, w: 2.0, h: 0.5, fontSize: 13, bold: true, valign: 'middle' })
    T(s, b, { x: X + 2.25, y: yy + 0.08, w: Wc - 2.45, h: 0.5, fontSize: 12, color: SOFT, valign: 'middle' })
  })
  T(s, 'Test counts are software-engineering evidence, not model accuracy.', { x: X, y: 6.72, w: Wc, h: 0.25, fontSize: 10.5, color: MUTED })
  notes(s)
}

// ================================================================ 6. AI APPROACH — correlation vs intervention
{
  const s = addSlide('CT_CONTENT', SEC[3])
  kicker(s, '04', 'TRACK-SPECIFIC GUIDANCE  ·  AI')
  s.addText('Algorithmic causal AI: observe, then intervene', { placeholder: 'title' })
  const chain = [
    ['Structural causal modelling', 'Explicit equations define how each variable is produced'],
    ['Time-series causal discovery', 'PCMCI+ with conditional-independence tests (ParCorr)'],
    ['Paired do-interventions', 'Replace an equation, keep the noise, compare outcomes'],
    ['Episode-bootstrap uncertainty', 'Intervals from resampling whole simulated episodes'],
    ['Scenario-aware optimization', 'Rank actions on conservative bounds; reject harm'],
  ]
  chain.forEach(([a, b], i) => {
    const y = 1.8 + i * 0.93
    box(s, M, y, 5.5, 0.8)
    T(s, String(i + 1).padStart(2, '0'), { x: M + 0.2, y: y + 0.12, w: 0.5, h: 0.55, fontSize: 18, bold: true, color: CYAN, mono: true, valign: 'middle' })
    T(s, a, { x: M + 0.8, y: y + 0.1, w: 4.55, h: 0.3, fontSize: 14, bold: true })
    T(s, b, { x: M + 0.8, y: y + 0.42, w: 4.55, h: 0.3, fontSize: 12, color: SOFT })
  })
  T(s, 'Not GenAI: no LLM, RAG, agents, NLP, speech or vision, and no neural-network training.', { x: M, y: 6.5, w: 5.6, h: 0.3, fontSize: 11.5, color: AMBER })
  // hero: correlation vs intervention
  const X = 6.55, Wc = W - X - M
  box(s, X, 1.8, Wc, 4.95, { fill: '0D1822', line: '1D3A52' })
  T(s, [{ text: 'coolant_command', options: { color: CYAN } }, { text: '  and  ', options: { color: MUTED } }, { text: 'outlet_temperature', options: { color: AMBER } }], { x: X + 0.3, y: 2.0, w: Wc - 0.6, h: 0.35, fontSize: 15, mono: true })
  T(s, 'OBSERVED', { x: X + 0.3, y: 2.6, w: 2.8, h: 0.22, fontSize: 10, color: MUTED, bold: true, charSpacing: 2 })
  T(s, 'ρ = +0.98', { x: X + 0.3, y: 2.85, w: 2.9, h: 0.75, fontSize: 38, bold: true })
  T(s, 'Spearman correlation, pooled telemetry', { x: X + 0.3, y: 3.62, w: 2.9, h: 0.3, fontSize: 11.5, color: SOFT })
  T(s, 'INTERVENED', { x: X + 3.35, y: 2.6, w: 2.9, h: 0.22, fontSize: 10, color: MUTED, bold: true, charSpacing: 2 })
  T(s, [{ text: '−22.4', options: { color: CYAN, bold: true } }, { text: ' °C', options: { color: SOFT, fontSize: 20 } }], { x: X + 3.35, y: 2.85, w: 2.9, h: 0.75, fontSize: 38 })
  T(s, 'per unit do(coolant_command), 95% CI [−23.1, −21.6]', { x: X + 3.35, y: 3.62, w: 2.75, h: 0.5, fontSize: 11, color: SOFT })
  T(s, 'Opposite signs. The feedback controller raises the command because the temperature has already risen. Observation suggests "more coolant goes with hotter"; forcing the command shows "more coolant makes it cooler".',
    { x: X + 0.3, y: 4.35, w: Wc - 0.6, h: 1.2, fontSize: 13.5, color: TEXT, lineSpacingMultiple: 1.1 })
  T(s, 'So correlation alone cannot say what an intervention will do. CausalTwin estimates it directly.', { x: X + 0.3, y: 5.75, w: Wc - 0.6, h: 0.75, fontSize: 13.5, color: CYAN, bold: true })
  notes(s)
}

// ================================================================ 7. AI COMPONENTS + KEY RESULTS
{
  const s = addSlide('CT_CONTENT', SEC[3])
  kicker(s, '04', 'TRACK-SPECIFIC GUIDANCE  ·  AI')
  s.addText('Six AI components, each backed by measured results', { placeholder: 'title' })
  const C6 = [
    ['1  Synthetic SCM', 'The system under study', [['16', 'variables'], ['5', 'scenarios']], 'Lagged dynamics and a feedback controller; baseline and intervention arms are bit-identical before onset.', CYAN],
    ['2  Observational discovery', 'Hypotheses, not proof', [['0.55 / 0.89', 'lag-0 P / R'], ['0.19 / 0.91', 'lag-1 P / R']], 'TP 17 · FP 14 · FN 2 at lag 0; TP 10 · FP 42 · FN 1 at lag 1; SHD 71. 5 of 17 found adjacencies correctly oriented.', AMBER],
    ['3  Interventional response', 'What forcing a variable does', [['7,280', 'cells per view'], ['1,000', 'bootstrap reps']], '14 sources × 15 responses × 7 horizons × 5 scenarios; total effects with episode-bootstrap intervals.', CYAN],
    ['4  Intervention edge audit', 'Testing discovered edges', [['96', 'candidates'], ['22 / 49', 'support via indirect paths']], 'Interventional support for a candidate is not proof of a direct edge; the audit reports which is which.', CYAN],
    ['5  Reliability-aware engine', 'Conservative by design', [['33 / 35', 're-run on 400 new'], ['4 / 4', 'harm confirmed']], 'Screening on 100 episodes, independent confirmation; bounds widened 2× when reliability is reduced.', GREEN],
    ['6  Scenario-aware recommender', 'Known, robust, weighted', [['16 / 16', 'beneficial in reference'], ['0.0007', 'max regret']], 'Checked against an independent 1,000-episode reference that never feeds back into decisions.', GREEN],
  ]
  const cw = 3.9, chh = 2.42, gx = 0.17, gy = 0.18
  C6.forEach(([t, sub, stats, body, c], i) => {
    const x = M + (i % 3) * (cw + gx), y = 1.78 + Math.floor(i / 3) * (chh + gy)
    box(s, x, y, cw, chh)
    T(s, t, { x: x + 0.22, y: y + 0.16, w: cw - 0.44, h: 0.3, fontSize: 14, bold: true })
    T(s, sub, { x: x + 0.22, y: y + 0.46, w: cw - 0.44, h: 0.25, fontSize: 11, color: c })
    stats.forEach(([v, l], k) => {
      const sx = x + 0.22 + k * 1.82
      T(s, v, { x: sx, y: y + 0.8, w: 1.78, h: 0.45, fontSize: v.length > 7 ? 17 : 21, bold: true, mono: true, color: TEXT })
      T(s, l, { x: sx, y: y + 1.25, w: 1.78, h: 0.25, fontSize: 10.5, color: MUTED })
    })
    T(s, body, { x: x + 0.22, y: y + 1.6, w: cw - 0.44, h: 0.75, fontSize: 11, color: SOFT })
  })
  notes(s)
}

// ================================================================ 8. IMPACT — the contrast chart
{
  const s = addSlide('CT_CONTENT', SEC[4])
  kicker(s, '05', 'IMPACT & DEMO SUMMARY')
  s.addText('Same symptom, opposite outcomes: +0.422 versus −0.214', { placeholder: 'title' })
  const acts = [
    ['Clean heat exchanger   +0.422', 0.4216], ['Reduce load to 50%   +0.069', 0.0687], ['Reduce load to 65%   +0.002', 0.0020], ['Replace bearing   +0.001', 0.0013],
    ['Replace coolant pump   +0.00005', 0.000053], ['Force coolant to 90%   −0.066', -0.0656], ['Force coolant to 100%   −0.214', -0.2137],
  ].reverse()
  box(s, M, 1.78, 7.15, 4.92)
  T(s, 'Estimated ARR under cooling blockage, all tested actions', { x: M + 0.25, y: 1.95, w: 6.7, h: 0.3, fontSize: 13, bold: true })
  T(s, 'Absolute reduction in modelled failure probability; positive is beneficial. 400 paired confirmation episodes each.', { x: M + 0.25, y: 2.25, w: 6.7, h: 0.3, fontSize: 10.5, color: MUTED })
  s.addChart(pres.charts.BAR, [
    { name: 'Beneficial', labels: acts.map((a) => a[0]), values: acts.map((a) => (a[1] > 0 ? a[1] : 0)) },
    { name: 'Harmful', labels: acts.map((a) => a[0]), values: acts.map((a) => (a[1] < 0 ? a[1] : 0)) },
  ], {
    x: M + 0.1, y: 2.6, w: 6.95, h: 4.0, barDir: 'bar', barGrouping: 'stacked', barGapWidthPct: 45,
    chartColors: [GREEN, RED], showLegend: false, showValue: false,
    catAxisLabelPos: 'low', catAxisLabelColor: SOFT, catAxisLabelFontSize: 12, catAxisLabelFontFace: SANS, catAxisLineShow: false,
    valAxisLabelColor: MUTED, valAxisLabelFontSize: 10, valAxisLabelFontFace: SANS, valAxisMinVal: -0.3, valAxisMaxVal: 0.5, valAxisMajorUnit: 0.1,
    valAxisLabelFormatCode: '+0.0;−0.0;0', valGridLine: { color: '1C2633', size: 0.75 }, catGridLine: { style: 'none' }, plotArea: { fill: { color: PANEL } },
    altText: 'Bar chart of estimated absolute risk reduction for the seven tested actions under cooling blockage',
  })
  const X = 8.0, Wc = W - X - M
  box(s, X, 1.78, Wc, 1.5, { fill: '0C1A17', line: '1E5B48' })
  T(s, 'CLEAN_EXCHANGER', { x: X + 0.22, y: 1.92, w: Wc - 0.44, h: 0.25, fontSize: 11.5, color: GREEN, bold: true, mono: true })
  T(s, '+0.422', { x: X + 0.22, y: 2.18, w: 2.2, h: 0.6, fontSize: 30, bold: true, color: GREEN, mono: true })
  T(s, 'decision lower bound +0.385\nCONDITIONAL (reliability reduced)', { x: X + 2.3, y: 2.25, w: Wc - 2.5, h: 0.9, fontSize: 11, color: SOFT })
  box(s, X, 3.42, Wc, 1.5, { fill: '1E1012', line: '6B2A2E' })
  T(s, 'COOLANT_COMMAND_100', { x: X + 0.22, y: 3.56, w: Wc - 0.44, h: 0.25, fontSize: 11.5, color: RED, bold: true, mono: true })
  T(s, '−0.214', { x: X + 0.22, y: 3.82, w: 2.2, h: 0.6, fontSize: 30, bold: true, color: RED, mono: true })
  T(s, 'pressure 2.91 → 4.28 bar\nREJECTED_HARMFUL', { x: X + 2.3, y: 3.89, w: Wc - 2.5, h: 0.9, fontSize: 11, color: SOFT })
  T(s, 'EXPECTED VALUE', { x: X, y: 5.1, w: Wc, h: 0.25, fontSize: 10.5, color: CYAN, bold: true, charSpacing: 2 })
  T(s, [
    { text: 'Evaluate interventions, not only predict faults', options: { bullet: true, breakLine: true } },
    { text: 'Compare alternatives and reject condition-specific harm', options: { bullet: true, breakLine: true } },
    { text: 'Make uncertainty and evidence visible and auditable', options: { bullet: true } },
  ], { x: X, y: 5.4, w: Wc, h: 1.0, fontSize: 12, color: SOFT, paraSpaceAfter: 4 })
  T(s, 'Model-based values; no plant costs or field outcomes were measured, so no savings are claimed.', { x: X, y: 6.42, w: Wc, h: 0.45, fontSize: 10, color: MUTED })
  notes(s)
}

// ================================================================ 9. DIFFERENTIATORS + LIMITS
{
  const s = addSlide('CT_CONTENT', SEC[4])
  kicker(s, '05', 'IMPACT & DEMO SUMMARY')
  s.addText('What sets it apart, and what it does not claim', { placeholder: 'title' })
  T(s, 'KEY DIFFERENTIATORS', { x: M, y: 1.78, w: 6, h: 0.25, fontSize: 10.5, color: CYAN, bold: true, charSpacing: 2 })
  const D = [
    'Explicit structural causal model with known ground truth',
    'Discovery from multivariate telemetry, scored honestly',
    'Correlation separated from interventional effect',
    'Paired, common-random-number experiments',
    'Independent screening and confirmation seeds',
    'Reliability-aware, conditional recommendations',
    'Robust (maximin) and probability-weighted modes',
    'Harmful actions rejected, not averaged away',
    'Auditable reasoning trace for every decision',
    'Live, publicly deployed application',
  ]
  D.forEach((d, i) => {
    const x = M + (i % 2) * 3.15, y = 2.12 + Math.floor(i / 2) * 0.9
    box(s, x, y, 3.0, 0.78)
    T(s, d, { x: x + 0.2, y: y + 0.08, w: 2.65, h: 0.62, fontSize: 12, valign: 'middle' })
  })
  const X = 7.15, Wc = W - X - M
  box(s, X, 1.75, Wc, 4.95, { fill: '1A160C', line: '5C4A1E' })
  T(s, 'HONEST LIMITS', { x: X + 0.3, y: 1.95, w: Wc - 0.6, h: 0.25, fontSize: 10.5, color: AMBER, bold: true, charSpacing: 2 })
  T(s, [
    'The structural causal model is synthetic',
    'No real compressor field validation yet',
    'Scenario diagnosis is not automated',
    'Scenario probabilities are operator-supplied',
    'Seven action templates; the action space is not exhaustive',
    'No real costs or certified safety limits supplied',
    'Intervals reflect episode variability, not all model uncertainty',
    'The 2× reliability widening is a heuristic, not a guarantee',
    'Discovery has false positives and unresolved orientation',
  ].map((t, i, a) => ({ text: t, options: { bullet: true, breakLine: i < a.length - 1 } })), { x: X + 0.3, y: 2.3, w: Wc - 0.6, h: 3.4, fontSize: 12.5, color: TEXT, paraSpaceAfter: 5 })
  T(s, 'Still valuable: every number is reproducible from the repository and checked against a known ground truth. That makes it a sound base for validation on real telemetry.', { x: X + 0.3, y: 5.8, w: Wc - 0.6, h: 0.8, fontSize: 11.5, color: AMBER })
  notes(s)
}

// ================================================================ 10. DEMO FLOW
{
  const s = addSlide('CT_CONTENT', SEC[4])
  kicker(s, '05', 'IMPACT & DEMO SUMMARY')
  s.addText('Demo: nine steps through the live console', { placeholder: 'title' })
  const steps = [
    'Open causal-twin.onrender.com',
    'Decision Console → Known scenario → Cooling blockage',
    'Run recommendation',
    'CLEAN_EXCHANGER is selected (conditional)',
    'Check ARR +0.4216, lower bound +0.3851, n = 400, seed 9191',
    'Open the ranked alternatives table',
    'Forced coolant 90% and 100% are rejected as harmful',
    'Switch to Robust or Probability-weighted mode',
    'Open the reasoning trace and the warnings panel',
  ]
  steps.forEach((t, i) => {
    const y = 1.8 + i * 0.48
    s.addShape(pres.shapes.OVAL, { x: M, y: y + 0.04, w: 0.34, h: 0.34, fill: { color: i === 6 ? '2A1214' : '0F2A3A' }, line: { color: i === 6 ? RED : CYAN, width: 0.75 } })
    T(s, String(i + 1), { x: M, y: y + 0.04, w: 0.34, h: 0.34, fontSize: 11.5, bold: true, color: i === 6 ? RED : CYAN, align: 'center', valign: 'middle' })
    T(s, t, { x: M + 0.5, y: y + 0.02, w: 6.6, h: 0.4, fontSize: 13, color: i === 6 ? RED : TEXT, valign: 'middle' })
  })
  T(s, [
    { text: 'Live: ', options: { color: MUTED } }, { text: 'https://causal-twin.onrender.com', options: { color: CYAN, hyperlink: { url: 'https://causal-twin.onrender.com' } } }, { text: '\n', options: { breakLine: true } },
    { text: 'Code: ', options: { color: MUTED } }, { text: 'https://github.com/arnavgupta2004/Casual-Twin', options: { color: CYAN, hyperlink: { url: 'https://github.com/arnavgupta2004/Casual-Twin' } } },
  ], { x: M, y: 6.2, w: 7.0, h: 0.55, fontSize: 11 })
  // the real alternatives table from the live console, cropped to rank, action, status, ARR and decision LB
  const ih = 4.62, iw = ih * 1040 / 1090, X = W - M - iw
  s.addImage({ path: UI('known_alternatives_crop.png'), x: X, y: 1.8, w: iw, h: ih, altText: 'Live console ranked alternatives table: clean heat exchanger selected, forced coolant 90% and 100% rejected as harmful' })
  s.addShape(pres.shapes.RECTANGLE, { x: X, y: 1.8, w: iw, h: ih, fill: { type: 'none' }, line: { color: LINE, width: 0.75 } })
  T(s, 'Steps 4–7: ranked alternatives in the live console (screenshot, columns cropped)', { x: X, y: 1.8 + ih + 0.08, w: iw, h: 0.4, fontSize: 10, color: MUTED })
  notes(s)
}

// ================================================================ 11. AI CHECKLIST 1/2
const tblOpts = (colW) => ({ x: M, y: 1.75, w: W - 2 * M, colW, fontFace: SANS, fontSize: 11.5, color: TEXT, valign: 'middle', border: { type: 'solid', pt: 0.75, color: LINE }, fill: { color: PANEL }, margin: [0.05, 0.1, 0.05, 0.1] })
const hdr = (t) => ({ text: t, options: { bold: true, color: CYAN, fill: { color: '0D1822' }, fontSize: 11 } })
const tag = (t, c) => ({ text: t, options: { bold: true, color: c, fontSize: 11 } })
{
  const s = addSlide('CT_CONTENT', SEC[5])
  kicker(s, 'AI', 'TRACK CHECKLIST  ·  1 / 2')
  s.addText('Models, provider, data and training', { placeholder: 'title' })
  const rows = [
    [hdr('Item'), hdr('Status'), hdr('Details')],
    ['A  Models used', tag('Implemented', GREEN), 'Model: structural causal model (16 equations).  Algorithm: PCMCI+.  CI tests: ParCorr (primary), GPDC (nonlinear diagnostic).  Baselines: PC, GES.  Estimators: paired intervention contrasts, episode bootstrap.  Decision policy: scenario-aware optimizer (known / robust maximin / weighted). None of these is a trained neural model.'],
    ['B  Model / provider', tag('None used', AMBER), 'No foundation LLM and no external generative-AI API in the runtime scientific pipeline. All computation is in-repository Python.'],
    ['C  Dataset(s)', tag('Synthetic', AMBER), 'Generated by the SCM; no real plant data.  Discovery: 250 episodes, 180,000 time points.  Interventional evidence: 50 paired pulse + 30 paired action episodes per scenario, 400-episode coverage reference.  Optimization: 100 screening episodes per cell (35 cells), 400 confirmation episodes (33 cells), 1,000-episode offline reference.'],
    ['D  Fine-tuning', tag('Not applicable', MUTED), 'No neural foundation model or pretrained generative model was fine-tuned.'],
    ['E  Training time', tag('Not applicable', MUTED), 'No neural training. Experiment execution times (local CPU, not training): optimizer 15.3 s, offline validation 24.5 s, Phase 3 evidence run 37.3 s.'],
  ]
  s.addTable(rows, { ...tblOpts([2.1, 1.45, 8.58]), rowH: [0.38, 1.05, 0.62, 1.05, 0.5, 0.62] })
  T(s, 'Dataset sizes are listed per experiment and are not summed: each phase draws its own episodes with its own seeds.', { x: M, y: 6.55, w: W - 2 * M, h: 0.3, fontSize: 10.5, color: MUTED })
  notes(s)
}

// ================================================================ 12. AI CHECKLIST 2/2
{
  const s = addSlide('CT_CONTENT', SEC[5])
  kicker(s, 'AI', 'TRACK CHECKLIST  ·  2 / 2')
  s.addText('Tokens, latency, hardware and pipeline type', { placeholder: 'title' })
  const rows = [
    [hdr('Item'), hdr('Status'), hdr('Details')],
    ['F  Token usage', tag('Not applicable', MUTED), 'No LLM inference calls. Known-scenario, robust and weighted recommendations each use 0 LLM tokens; the decision engine evaluates stored evidence cells.'],
    ['G  End-to-end latency', tag('Observed', GREEN), 'Single smoke-test runs against the public deployment; see the table below. Not a benchmark, average, p95 or SLA. The free Render backend can cold-start after inactivity (about a minute).'],
    ['H  GPU + memory', tag('CPU only', AMBER), 'GPU: none. VRAM: not applicable. About 157 MB peak API process RSS in a local macOS smoke sequence (not a Render production figure); optimizer run peak 579 MB locally.'],
    ['I  Embeddings / vector DB', tag('Not applicable', MUTED), 'No embedding pipeline or vector database is implemented.'],
    ['J  RAG / agent / multimodal', tag('Not applicable', MUTED), 'No RAG, agent orchestration or multimodal pipeline. CausalTwin is an algorithmic causal-AI system.'],
  ]
  s.addTable(rows, { ...tblOpts([2.3, 1.45, 8.38]), rowH: [0.36, 0.6, 0.6, 0.6, 0.4, 0.4] })
  const L = [
    ['Request', 'Health', 'Scenarios', 'Actions', 'Known', 'Robust', 'Weighted', 'Telemetry'],
    ['Earlier run (s)', '0.91', '0.50', '0.54', '0.96', '1.03', '0.48', '2.36'],
    ['Re-run, 5 Dec 2026 (s)', '3.05', '0.97', '4.42', '1.33', '0.71', '1.00', '4.96'],
  ]
  const lr = L.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: i === 0 || j === 0, color: i === 0 ? CYAN : j === 0 ? SOFT : TEXT, fontFace: j > 0 && i > 0 ? MONO : SANS, align: j === 0 ? 'left' : 'center', fill: { color: i === 0 ? '0D1822' : PANEL } } })))
  s.addTable(lr, { x: M, y: 5.25, w: W - 2 * M, colW: [2.5, 1.376, 1.376, 1.376, 1.376, 1.376, 1.376, 1.377], fontFace: SANS, fontSize: 11.5, color: TEXT, valign: 'middle', border: { type: 'solid', pt: 0.75, color: LINE }, rowH: [0.36, 0.36, 0.36], margin: [0.04, 0.1, 0.04, 0.1] })
  T(s, 'Each value is one request, client-side, including network time. Both runs passed all 8 checks.', { x: M, y: 6.4, w: W - 2 * M, h: 0.3, fontSize: 10.5, color: MUTED })
  notes(s)
}

pres.writeFile({ fileName: OUT }).then((f) => console.log('wrote', f))
