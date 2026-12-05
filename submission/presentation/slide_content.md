# CausalTwin — SNH'26 presentation: slide content

The on-slide text of `CausalTwin_SNH26_Presentation.pptx` (version 2), extracted from the built file with the speaker notes removed (they are in `presenter_notes.md`). Section order follows the official template: 01 Basic Information, 02 Problem & Context, 03 Solution Overview, 04 Track-Specific Guidance (AI), 05 Impact & Demo Summary, then the AI Track Checklist (A–J).

Text in a slide appears in reading-tree order, so side-by-side columns may interleave. Version 1 is kept in `archive/presentation_v1/` at the repository root.

<!-- Slide number: 1 -->
01  BASIC INFORMATION
SNH'26  —  BUILD. BREAK. INNOVATE.
FULL NAME
CausalTwin
Arnav Gupta
TRACK NAME
AI
Causal Intelligence Console
PROJECT / REGISTRATION ID
SNH-6LB9DYSW
Don't just predict the failure.
Understand what changes it.
Registration ID from the official SNH confirmation, which lists no separate Project ID.
PROJECT TITLE
CausalTwin — Causal Intelligence Console
+0.422
−0.214
MAPPED PROBLEM STATEMENT
SNH-AI-01
Clean the heat exchanger
Force coolant to 100%
CausalTwin: AI That Discovers Why a System Is Failing
Change in modelled failure risk (probability units) under cooling blockage, 400 paired episodes. Synthetic model.
Live   causal-twin.onrender.com

Code  github.com/arnavgupta2004/Casual-Twin
CausalTwin  ·  SNH'26  ·  Track: AI  ·  SNH-AI-01

<!-- Slide number: 2 -->
02  PROBLEM & CONTEXT
The obvious fix can make the system worse
Cooling blockage
Force coolant to 100%
OFFICIAL PROBLEM STATEMENT  ·  SNH-AI-01
"Industrial systems generate large volumes of multivariate time-series and operational event data. Conventional predictive maintenance systems can identify abnormal patterns and estimate equipment failure probabilities, but often struggle to distinguish correlation from causation. Consequently, they cannot reliably determine which operational variables are responsible for failures or which interventions would actually mitigate them. There is a need for an intelligent causal diagnosis system that discovers potential causal relationships, evaluates intervention effects and recommends evidence-supported actions to prevent or reduce system failures."
OUTLET TEMPERATURE
↓ falls
55.4 → 51.2 °C
COOLANT PRESSURE
↑ above 3.0 bar
2.91 → 4.28 bar
FAILURE RISK
↑ rises by 0.214
0.433 → 0.647
Window means, 400 paired episodes. 3.0 bar is a synthetic-model reference, not a certified safety limit.
2

<!-- Slide number: 3 -->
02  PROBLEM & CONTEXT
Built for the people who choose the intervention
Reliability engineers
1
MAPPED HACKATHON CHALLENGE
What is driving this failure?
SNH-AI-01
Predictive maintenance engineers
2
CausalTwin: AI That Discovers Why a System Is Failing
What will this action actually change?
Plant operations teams
3
Discover
Is this action safe in today's condition?
PCMCI+ causal discovery
Evaluate
Maintenance planners
4
Paired do() experiments
Which corrective action comes first?
Recommend
Industrial AI and monitoring teams
5
Scenario-aware decisions
Is the evidence auditable?
3

<!-- Slide number: 4 -->
03  SOLUTION OVERVIEW
Five phases, one causal pipeline
PHASE 1
PHASE 2
PHASE 3
PHASE 4
PHASE 5
Structural causal twin
Causal discovery
Interventional evidence
Optimization
Console
16 variables, 5 scenarios
Nonlinear equations and feedback
Paired intervention foundation
Observed telemetry
PCMCI+ and baselines
Candidate causal graph
Paired do() experiments
Shared exogenous noise
Total effects and uncertainty
Seven tested actions
Independent confirmation
Scenario-aware decisions
FastAPI
React / TypeScript
Evidence and explanations
The system under study
Hypotheses from data
What actions really do
Cautious decisions
Inspectable evidence
Phases 2–4 run offline and save an evidence package. The API serves decisions from it; the console only displays them.
4

<!-- Slide number: 5 -->
03  SOLUTION OVERVIEW
What was built, and how it is verified
TECHNOLOGY
IMPLEMENTATION IN NUMBERS
16
180,000
Simulation & statistics
Python · NumPy · pandas · SciPy
variables in the structural causal model
time points, 250 episodes for discovery
Causal discovery
7,280
33 / 35
Tigramite (PCMCI+) · causal-learn · scikit-learn · dcor
intervention-response cells per view
optimizer cells confirmed on new episodes
Backend & decision engine
302
53
FastAPI · Pydantic · Uvicorn · pytest
backend tests
frontend tests
Frontend & deployment
8 / 8
Test counts are software evidence, not model accuracy.
React 19 · TypeScript · Vite · Tailwind CSS · Recharts · Vitest · Render
checks pass on the live deployment
5

<!-- Slide number: 6 -->
04  TRACK-SPECIFIC GUIDANCE  ·  AI
Correlation does not tell us what an intervention will do
OBSERVED
THE FEEDBACK LOOP
ρ = +0.98
Spearman, pooled telemetry: they rise together
more coolant → cooler
coolant_command
outlet_temperature
INTERVENED  ·  DO(COOLANT_COMMAND)
hotter → controller raises the command
−22.4 °C
per unit forced. Opposite sign: it cools.
In observed data the loop makes both rise together.
95% CI [−23.1, −21.6] · sustained effect, 30 paired episodes
Structural model
Discovery
Intervention
Uncertainty
Optimization
6

<!-- Slide number: 7 -->
04  TRACK-SPECIFIC GUIDANCE  ·  AI
Six AI components, each with a measured result
1  Structural causal model
2  Observational discovery
3  Interventional response
The system under study
Hypotheses from telemetry
What forcing a variable does
16 · 5
0.55 / 0.89
7,280
variables · scenarios
lag-0 precision / recall · SHD 71
response cells per view
Ground truth used only to evaluate
Hypotheses, not proof
Total effects, 1,000 bootstrap reps
4  Intervention edge audit
5  Reliability-aware engine
6  Optimizer
Tests each discovered edge
Screen, then confirm
Known, robust or weighted
43 / 131
33 / 35
16 / 16
tests supported · 96 candidates
cells confirmed on 400 new episodes
beneficial in reference · regret ≤ 0.0007
Support is not proof of a direct edge
Confirmation uses independent episodes
Validated against the synthetic model
7

<!-- Slide number: 8 -->
05  IMPACT & DEMO SUMMARY
Same symptom, opposite outcomes
All seven tested actions under cooling blockage
CLEAN_EXCHANGER
+0.422
ARR (probability units) · 400 paired confirmation episodes each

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

decision lower bound +0.385
CONDITIONAL_RECOMMENDATION
COOLANT_COMMAND_100
−0.214
pressure 2.91 → 4.28 bar
REJECTED_HARMFUL
Synthetic-model results; no savings are claimed.
8

<!-- Slide number: 9 -->
05  IMPACT & DEMO SUMMARY
What sets it apart, and what it does not claim
IMPLEMENTED DIFFERENTIATORS
HONEST LIMITS
Synthetic model; no plant validation
01
02
No real costs or certified safety limits supplied
Structural causal modelling
Intervention-based evidence
Operator-supplied scenario probabilities
Scenario diagnosis is not automated
A known ground truth to test against
Paired do() experiments, not correlation
Seven tested actions, not exhaustive
Best of the tested templates, not globally optimal
03
04
Uncertainty only partly captured
Uncertainty-aware optimization
Auditable recommendations
Intervals miss some model uncertainty; 2× widening is heuristic; discovery has false positives
Conservative bounds; harm is rejected
A reasoning trace for every decision
NOT YET IMPLEMENTED  ·  FUTURE WORK
Real-telemetry validation · automated diagnosis · costs
9

<!-- Slide number: 10 -->
05  IMPACT & DEMO SUMMARY
Demo: four steps in the live console
![Live console ranked alternatives table: clean heat exchanger selected; forced coolant 90% and 100% rejected as harmful in cooling blockage](Image 0)
Select cooling blockage
1
Run the causal recommendation
2
Compare beneficial and harmful interventions
3
Inspect the evidence and uncertainty
4
SELECTED IN THE LIVE CONSOLE
CLEAN_EXCHANGER · +0.4216 · LB +0.3851
Live  https://causal-twin.onrender.com

Code  https://github.com/arnavgupta2004/Casual-Twin
Screenshot of the live console (ranked alternatives, cropped)
10

<!-- Slide number: 11 -->
AI  TRACK CHECKLIST  ·  1 / 2
Models, provider, data and training

| Item | Status | Details |
| --- | --- | --- |
| A Models used | Implemented | Structural causal model · PCMCI+ with ParCorr and GPDC · PC / GES baselines · paired intervention estimators · scenario-aware optimizer. No trained neural model. |
| B Model / provider | None | No foundation LLM or external generative-AI provider in the runtime pipeline. |
| C Dataset(s) | Synthetic | Synthetic industrial telemetry from the model; no real plant data. Discovery: 250 episodes, 180,000 time points. |
| D Fine-tuning | Not applicable | Nothing was fine-tuned. |
| E Training time | Not applicable | No neural model training. Experiment runtimes (local CPU): Phase 3 37.3 s · optimizer 15.3 s · validation 24.5 s. |

Each phase draws its own episodes; sizes are per experiment and not summed (full breakdown in the speaker notes).
11

<!-- Slide number: 12 -->
AI  TRACK CHECKLIST  ·  2 / 2
Tokens, latency, hardware and pipeline type

| Item | Status | Details |
| --- | --- | --- |
| F Token usage | Not applicable | No LLM inference: 0 tokens per recommendation. |
| G End-to-end latency | Observed | Single-request timings from two smoke-test runs (below). Not a benchmark or guarantee. |
| H GPU + memory | CPU only | No GPU or VRAM. ~157 MB peak API memory (measured locally). |
| I Embeddings / vector DB | Not implemented | No embedding pipeline or vector database. |
| J RAG / agent / multimodal | Not implemented | No RAG, agents or multimodal pipeline. |

| Request time (s) | Health | Scenarios | Actions | Known | Robust | Weighted | Telemetry |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Earlier run | 0.91 | 0.50 | 0.54 | 0.96 | 1.03 | 0.48 | 2.36 |
| Re-run, 5 Dec 2026 | 3.05 | 0.97 | 4.42 | 1.33 | 0.71 | 1.00 | 4.96 |

One request each, client-side, incl. network. Free Render tier: about 1 min cold start after inactivity.
12
