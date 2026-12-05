# CausalTwin — SNH'26 presentation: slide content

The on-slide text of `CausalTwin_SNH26_Presentation.pptx`, extracted from the built file (speaker notes are in `presenter_notes.md`). Section order follows the official template: 01 Basic Information, 02 Problem & Context, 03 Solution Overview, 04 Track-Specific Guidance (AI), 05 Impact & Demo Summary, then the AI Track Checklist (A–J).

Text in a slide appears in reading-tree order, so side-by-side columns may interleave.

<!-- Slide number: 1 -->
01  BASIC INFORMATION
SNH'26  —  BUILD. BREAK. INNOVATE.
CausalTwin
FULL NAME
Arnav Gupta
TRACK NAME
Causal Intelligence Console
AI
Don't just predict the failure. Understand what changes it.
PROJECT ID
[PROJECT ID — TO BE FILLED]
Registration ID on the SNH confirmation: SNH-6LB9DYSW
PROJECT TITLE
CausalTwin — Causal Intelligence Console
+0.422
−0.214
MAPPED PROBLEM STATEMENT
Clean the heat exchanger
conditional recommendation
Force coolant to 100%
rejected as harmful
SNH-AI-01 — CausalTwin: AI That Discovers Why a System Is Failing
Absolute reduction in modelled failure risk (probability units) under cooling blockage, 400 paired episodes. Synthetic model.
Live: causal-twin.onrender.com

Code: github.com/arnavgupta2004/Casual-Twin
CausalTwin  ·  SNH'26  ·  Track: AI  ·  SNH-AI-01

<!-- Slide number: 2 -->
02  PROBLEM & CONTEXT
Prediction flags failure. It cannot say which fix works
THE WRONG FIX, IN THE MODEL
OFFICIAL PROBLEM STATEMENT  ·  SNH-AI-01
Cooling blockage. The outlet runs hot, so the obvious response is to force the coolant command to 100%.
"Industrial systems generate large volumes of multivariate time-series and operational event data. Conventional predictive maintenance systems can identify abnormal patterns and estimate equipment failure probabilities, but often struggle to distinguish correlation from causation. Consequently, they cannot reliably determine which operational variables are responsible for failures or which interventions would actually mitigate them. There is a need for an intelligent causal diagnosis system that discovers potential causal relationships, evaluates intervention effects and recommends evidence-supported actions to prevent or reduce system failures."
OUTLET TEMPERATURE
55.4  →  51.2 °C
cooler
COOLANT PRESSURE
2.91  →  4.28 bar
above the 3.0 bar model reference
FAILURE RISK (MODEL)
0.433  →  0.647
risk rises by 0.214
Why it matters  An action can treat the symptom while worsening the mechanism. That wastes maintenance effort and can push a system further toward failure.
Window means over 400 paired episodes, do(coolant_command = 1.0) vs no intervention. The 3.0 bar line is a synthetic-model reference, not a certified safety limit.
2

<!-- Slide number: 3 -->
02  PROBLEM & CONTEXT
Built for the people who must choose the intervention
TARGET USERS / STAKEHOLDERS
MAPPED HACKATHON CHALLENGE
Reliability engineers
SNH-AI-01
1
Which variables drive the failure, and how sure is that?
CausalTwin: AI That Discovers Why a System Is Failing
Predictive maintenance engineers
2
Move from an anomaly score to the effect of a specific action.
Discovers potential causal relationships
→  PCMCI+ on telemetry, scored against the model's known graph
Plant operations teams
3
Is this action safe in the condition the plant is in now?
Evaluates intervention effects
Maintenance planners
→  Paired do() experiments with shared noise and bootstrap intervals
4
Compare corrective actions before committing crews and parts.
Recommends evidence-supported actions
Industrial AI and monitoring teams
→  Scenario-aware ranking on conservative decision bounds
5
Evidence that is auditable, uncertainty-aware and reproducible.
3

<!-- Slide number: 4 -->
03  SOLUTION OVERVIEW
Five phases: from structural model to decision console
PHASE 1
PHASE 2
PHASE 3
PHASE 4
PHASE 5
Structural causal digital twin
Observational causal discovery
Interventional causal evidence
Scenario-aware optimization
Causal Intelligence Console
INPUT
INPUT
INPUT
INPUT
INPUT
16 variables · 5 scenario contexts
Observed telemetry only (14 variables)
Simulator + Phase 2 candidate edges
7 action templates + no intervention
FastAPI responses
METHOD
METHOD
METHOD
METHOD
METHOD
Nonlinear structural equations, lag-1 dynamics, feedback controller, do() operator
PCMCI+ with ParCorr; GPDC diagnostic; PC and GES baselines; BH-FDR
Paired do() pulses and actions, shared exogenous noise, episode bootstrap
Screening → independent confirmation, envelopes, reliability rules
React/TypeScript rendering; computes no effects itself
OUTPUT
OUTPUT
OUTPUT
OUTPUT
OUTPUT
Telemetry; ground-truth graph kept for evaluation only
Candidate graph, scored offline against ground truth
Total effects, edge audit, correlation vs intervention
Evidence package; known, robust and weighted decisions
Rankings, evidence, warnings, traces, policy sandbox
OFFLINE  ·  Python CLI
RUNTIME  ·  FastAPI on Render
BROWSER  ·  React console
Phases 2–4 experiments run as scripts and write versioned artifacts to the repository
Simulator generates telemetry; the decision engine answers requests from the saved Phase 4 package
Calls the API and shows only what it returns: no mock data, no client-side effect estimates
4

<!-- Slide number: 5 -->
03  SOLUTION OVERVIEW
Built: a tested engine, an API and a deployed console
KEY TECHNOLOGIES (VERIFIED IN THE REPOSITORY)
BUILT DURING THE HACKATHON
Simulation & statistics
Simulator
16-variable SCM, 5 scenarios, do() operator; ground truth generated from the code
Python
NumPy
pandas
SciPy
Discovery benchmark
250 episodes · 180,000 time points, scored against the known graph
Causal discovery
Tigramite (PCMCI+, ParCorr, GPDC)
causal-learn (PC, GES)
scikit-learn
dcor
Causal-evidence pipeline
7,280-cell response matrix per view; 96 candidate edges audited
API
Optimizer
35 scenario × action cells; 33 re-run on 400 new episodes
FastAPI
Pydantic
Uvicorn
Console
API + console
5 endpoints; 5 screens incl. policy sandbox and telemetry
React 19
TypeScript
Vite
Tailwind CSS
Recharts
Quality & deployment
Verification
302 backend + 53 frontend tests; live smoke test 8/8
pytest
Vitest
Render
Test counts are software-engineering evidence, not model accuracy.
5

<!-- Slide number: 6 -->
04  TRACK-SPECIFIC GUIDANCE  ·  AI
Algorithmic causal AI: observe, then intervene
Structural causal modelling
01
coolant_command  and  outlet_temperature
Explicit equations define how each variable is produced
OBSERVED
INTERVENED
Time-series causal discovery
02
ρ = +0.98
−22.4 °C
PCMCI+ with conditional-independence tests (ParCorr)
Spearman correlation, pooled telemetry
per unit do(coolant_command), 95% CI [−23.1, −21.6]
Paired do-interventions
03
Replace an equation, keep the noise, compare outcomes
Opposite signs. The feedback controller raises the command because the temperature has already risen. Observation suggests "more coolant goes with hotter"; forcing the command shows "more coolant makes it cooler".
Episode-bootstrap uncertainty
04
Intervals from resampling whole simulated episodes
Scenario-aware optimization
05
So correlation alone cannot say what an intervention will do. CausalTwin estimates it directly.
Rank actions on conservative bounds; reject harm
Not GenAI: no LLM, RAG, agents, NLP, speech or vision, and no neural-network training.
6

<!-- Slide number: 7 -->
04  TRACK-SPECIFIC GUIDANCE  ·  AI
Six AI components, each backed by measured results
1  Synthetic SCM
2  Observational discovery
3  Interventional response
The system under study
Hypotheses, not proof
What forcing a variable does
16
5
0.55 / 0.89
0.19 / 0.91
7,280
1,000
variables
scenarios
lag-0 P / R
lag-1 P / R
cells per view
bootstrap reps
Lagged dynamics and a feedback controller; baseline and intervention arms are bit-identical before onset.
TP 17 · FP 14 · FN 2 at lag 0; TP 10 · FP 42 · FN 1 at lag 1; SHD 71. 5 of 17 found adjacencies correctly oriented.
14 sources × 15 responses × 7 horizons × 5 scenarios; total effects with episode-bootstrap intervals.
4  Intervention edge audit
5  Reliability-aware engine
6  Scenario-aware recommender
Testing discovered edges
Conservative by design
Known, robust, weighted
96
22 / 49
33 / 35
4 / 4
16 / 16
0.0007
candidates
support via indirect paths
re-run on 400 new
harm confirmed
beneficial in reference
max regret
Interventional support for a candidate is not proof of a direct edge; the audit reports which is which.
Screening on 100 episodes, independent confirmation; bounds widened 2× when reliability is reduced.
Checked against an independent 1,000-episode reference that never feeds back into decisions.
7

<!-- Slide number: 8 -->
05  IMPACT & DEMO SUMMARY
Same symptom, opposite outcomes: +0.422 versus −0.214
CLEAN_EXCHANGER
Estimated ARR under cooling blockage, all tested actions
+0.422
Absolute reduction in modelled failure probability; positive is beneficial. 400 paired confirmation episodes each.
decision lower bound +0.385
CONDITIONAL (reliability reduced)

### Chart

| Category | Beneficial | Harmful |
| --- | --- | --- |
| Force coolant to 100% −0.214 | 0.0 | -0.2137 |
| Force coolant to 90% −0.066 | 0.0 | -0.0656 |
| Replace coolant pump +0.00005 | 5.3e-05 | 0.0 |
| Replace bearing +0.001 | 0.0013 | 0.0 |
| Reduce load to 65% +0.002 | 0.002 | 0.0 |
| Reduce load to 50% +0.069 | 0.0687 | 0.0 |
| Clean heat exchanger +0.422 | 0.4216 | 0.0 |

COOLANT_COMMAND_100
−0.214
pressure 2.91 → 4.28 bar
REJECTED_HARMFUL
EXPECTED VALUE
Evaluate interventions, not only predict faults
Compare alternatives and reject condition-specific harm
Make uncertainty and evidence visible and auditable
Model-based values; no plant costs or field outcomes were measured, so no savings are claimed.
8

<!-- Slide number: 9 -->
05  IMPACT & DEMO SUMMARY
What sets it apart, and what it does not claim
KEY DIFFERENTIATORS
HONEST LIMITS
Explicit structural causal model with known ground truth
Discovery from multivariate telemetry, scored honestly
The structural causal model is synthetic
No real compressor field validation yet
Scenario diagnosis is not automated
Scenario probabilities are operator-supplied
Seven action templates; the action space is not exhaustive
No real costs or certified safety limits supplied
Intervals reflect episode variability, not all model uncertainty
The 2× reliability widening is a heuristic, not a guarantee
Discovery has false positives and unresolved orientation
Correlation separated from interventional effect
Paired, common-random-number experiments
Independent screening and confirmation seeds
Reliability-aware, conditional recommendations
Robust (maximin) and probability-weighted modes
Harmful actions rejected, not averaged away
Auditable reasoning trace for every decision
Live, publicly deployed application
Still valuable: every number is reproducible from the repository and checked against a known ground truth. That makes it a sound base for validation on real telemetry.
9

<!-- Slide number: 10 -->
05  IMPACT & DEMO SUMMARY
Demo: nine steps through the live console
*Image:* ![Live console ranked alternatives table: clean heat exchanger selected, forced coolant 90% and 100% rejected as harmful](Image 0)
Open causal-twin.onrender.com
1
Decision Console → Known scenario → Cooling blockage
2
Run recommendation
3
CLEAN_EXCHANGER is selected (conditional)
4
Check ARR +0.4216, lower bound +0.3851, n = 400, seed 9191
5
Open the ranked alternatives table
6
Forced coolant 90% and 100% are rejected as harmful
7
Switch to Robust or Probability-weighted mode
8
Open the reasoning trace and the warnings panel
9
Live: https://causal-twin.onrender.com

Code: https://github.com/arnavgupta2004/Casual-Twin
Steps 4–7: ranked alternatives in the live console (screenshot, columns cropped)
10

<!-- Slide number: 11 -->
AI  TRACK CHECKLIST  ·  1 / 2
Models, provider, data and training

| Item | Status | Details |
| --- | --- | --- |
| A Models used | Implemented | Model: structural causal model (16 equations). Algorithm: PCMCI+. CI tests: ParCorr (primary), GPDC (nonlinear diagnostic). Baselines: PC, GES. Estimators: paired intervention contrasts, episode bootstrap. Decision policy: scenario-aware optimizer (known / robust maximin / weighted). None of these is a trained neural model. |
| B Model / provider | None used | No foundation LLM and no external generative-AI API in the runtime scientific pipeline. All computation is in-repository Python. |
| C Dataset(s) | Synthetic | Generated by the SCM; no real plant data. Discovery: 250 episodes, 180,000 time points. Interventional evidence: 50 paired pulse + 30 paired action episodes per scenario, 400-episode coverage reference. Optimization: 100 screening episodes per cell (35 cells), 400 confirmation episodes (33 cells), 1,000-episode offline reference. |
| D Fine-tuning | Not applicable | No neural foundation model or pretrained generative model was fine-tuned. |
| E Training time | Not applicable | No neural training. Experiment execution times (local CPU, not training): optimizer 15.3 s, offline validation 24.5 s, Phase 3 evidence run 37.3 s. |

Dataset sizes are listed per experiment and are not summed: each phase draws its own episodes with its own seeds.
11

<!-- Slide number: 12 -->
AI  TRACK CHECKLIST  ·  2 / 2
Tokens, latency, hardware and pipeline type

| Item | Status | Details |
| --- | --- | --- |
| F Token usage | Not applicable | No LLM inference calls. Known-scenario, robust and weighted recommendations each use 0 LLM tokens; the decision engine evaluates stored evidence cells. |
| G End-to-end latency | Observed | Single smoke-test runs against the public deployment; see the table below. Not a benchmark, average, p95 or SLA. The free Render backend can cold-start after inactivity (about a minute). |
| H GPU + memory | CPU only | GPU: none. VRAM: not applicable. About 157 MB peak API process RSS in a local macOS smoke sequence (not a Render production figure); optimizer run peak 579 MB locally. |
| I Embeddings / vector DB | Not applicable | No embedding pipeline or vector database is implemented. |
| J RAG / agent / multimodal | Not applicable | No RAG, agent orchestration or multimodal pipeline. CausalTwin is an algorithmic causal-AI system. |

| Request | Health | Scenarios | Actions | Known | Robust | Weighted | Telemetry |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Earlier run (s) | 0.91 | 0.50 | 0.54 | 0.96 | 1.03 | 0.48 | 2.36 |
| Re-run, 5 Dec 2026 (s) | 3.05 | 0.97 | 4.42 | 1.33 | 0.71 | 1.00 | 4.96 |

Each value is one request, client-side, including network time. Both runs passed all 8 checks.
12

