# CausalTwin

**Causal digital twin of an industrial compressor cooling loop** — SNH'26 (SpectoV National
Hackathon), Track 1 (AI), problem statement SNH-AI-01.

*Don't just predict the failure. Understand what changes it.*

CausalTwin goes beyond failure prediction: it is built to discover causal structure, tell correlation
apart from interventional causality, simulate what-if interventions and recommend the ones that
actually reduce failure risk.

## At a glance

In a cooling blockage, the obvious fix makes things worse. Two of the seven tested actions, each
compared with no action over 400 paired confirmation episodes:

| Action | Absolute risk reduction | Decision |
|---|---:|---|
| Clean the heat exchanger | **+0.422** (lower bound +0.385) | `CONDITIONAL_RECOMMENDATION` |
| Force coolant to 100% | **−0.214** (risk *rises*; coolant pressure 2.91 → 4.28 bar) | `REJECTED_HARMFUL` |

Positive = risk reduction, in probability units. Forcing more coolant does cool the outlet
(55.4 → 51.2 °C), which is why it looks right, but it over-pressurises the blocked exchanger.

* **Correlation points the wrong way.** `coolant_command` and `outlet_temperature` have Spearman
  ρ = +0.98 in observed data, yet forcing the command lowers the temperature by 22.4 °C per unit.
  A feedback controller causes the correlation.
* **Discovery is treated as hypotheses.** PCMCI+ finds 89% of the true contemporaneous links but
  with many false positives (precision 0.55). Every candidate is then tested by intervention: 43 of
  131 tests show real influence.
* **Decisions are validated independently.** 16 of 16 selected actions are beneficial against a
  separate 1,000-episode reference (maximum regret 0.0007), and 4 of 4 harmful rejections are
  confirmed.
* **Not GenAI.** No LLM, embeddings, RAG or agents; CPU only.

> All results come from a synthetic structural causal model. They are not measurements of a real
> compressor, and no savings or field performance are claimed. See
> [Limitations](#limitations-and-open-risks).

**Hackathon submission:** presentation in [`submission/presentation/`](submission/presentation/)
([PDF](submission/presentation/CausalTwin_SNH26_Presentation.pdf),
[PPTX](submission/presentation/CausalTwin_SNH26_Presentation.pptx),
[presenter notes](submission/presentation/presenter_notes.md),
[claim audit](submission/presentation/claim_audit.md)); demo-video script and storyboard in
[`submission/video/`](submission/video/).

**Contents:** [Live demo](#live-demo) · [Quick start](#quick-start) ·
[The model](#the-model-in-one-page) · [Phase 1](#phase-1-results-from-docsvalidation_reportmd-seed-7-20-episodesscenario) ·
[Phase 2](#phase-2-causal-discovery) · [Phase 3](#phase-3-interventional-causal-evidence) ·
[Phase 4](#phase-4-scenario-aware-intervention-recommendation) ·
[Phase 5](#phase-5-causal-intelligence-console) · [Deployment](#deployment-render-0month) ·
[Layout](#repository-layout) · [Limitations](#limitations-and-open-risks) · [Roadmap](#roadmap)

## Live Demo

### ▶ [Open the live CausalTwin console: causal-twin.onrender.com](https://causal-twin.onrender.com)

| | |
|---|---|
| **Live Application** | <https://causal-twin.onrender.com> |
| **Backend API** | <https://causaltwin-api-tpmw.onrender.com> |
| **API Health** | <https://causaltwin-api-tpmw.onrender.com/health> |
| **Optimizer Evidence Package** | <https://causaltwin-api-tpmw.onrender.com/api/v1/optimizer/actions> |

CausalTwin is deployed on Render's free tier. The application uses a precomputed synthetic-model
evidence package and exposes live synthetic telemetry generation. The free backend may sleep after
inactivity, so its first request can take approximately one minute to wake.

The public deployment smoke test ([`scripts/smoke_test_deployment.py`](scripts/smoke_test_deployment.py))
passed all 8 checks against these URLs, including the CORS check for the live frontend. This is a
hackathon demonstration on a synthetic model, not industrial production infrastructure. Deployment
details: [`docs/deployment_render.md`](docs/deployment_render.md).

**This repository currently contains Phases 1–5.**
* **Phase 1** is the ground-truth engine that the rest of the product is evaluated against.
* **Phase 2** is a causal-discovery engine that learns a graph from *observed* telemetry only, plus a
  benchmark that scores it against the Phase 1 ground truth
  (see [Phase 2](#phase-2-causal-discovery)).
* **Phase 3** is an interventional evidence engine. It estimates *total* effects with paired `do()`
  experiments, audits the Phase 2 candidate edges, contrasts correlation with intervention, and
  estimates how much each maintenance action reduces risk in each scenario
  (see [Phase 3](#phase-3-interventional-causal-evidence)).
* **Phase 4** is a scenario-aware recommendation engine. For a known scenario, a set of plausible
  scenarios (maximin) or operator-weighted scenarios, it chooses among the seven tested actions and
  *no intervention*, or abstains. It uses independent confirmatory experiments, conservative
  uncertainty bounds and a full evidence trace
  (see [Phase 4](#phase-4-scenario-aware-intervention-recommendation)).
* **Phase 5** is the **Causal Intelligence Console**, a React operator interface over the API. It
  covers decision configuration, the evidence behind each recommendation, warnings, a policy
  sensitivity sandbox, synthetic telemetry and the methodology
  (see [Phase 5](#phase-5-causal-intelligence-console)).

The foundation that every phase builds on:

* A **structural causal model (SCM)** of a compressor with its cooling loop: 16 variables, explicit
  nonlinear structural equations, lagged thermal/mechanical dynamics and a feedback controller.
* **Five operating scenarios** (normal, cooling blockage, pump degradation, bearing wear, overload)
  that produce reproducible multivariate telemetry.
* A **known ground-truth causal graph** derived from the equations and stored separately for
  evaluation only.
* A real **do-operator**: interventions replace structural equations; baseline and intervened runs
  share every exogenous noise draw, so their difference is the intervention's effect on that exact episode.
* A **FastAPI** service and **302 automated backend tests** that check scientific properties rather
  than only checking that functions run, plus 53 frontend tests and a live API contract smoke test.

> Phase 1 effects are computed in the synthetic twin itself, from paired runs that share every
> noise draw. They describe the model, not any real compressor.

---

## Quick start

Requires Python ≥ 3.11 (tested on 3.12).

```bash
git clone https://github.com/arnavgupta2004/Casual-Twin.git
```

```bash
cd Casual-Twin
```

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r backend/requirements.txt
```

```bash
pip install -e "backend[dev]"
```

### Run the tests

```bash
cd backend && python -m pytest
```

### Generate data

```bash
python scripts/generate_dataset.py --sample
```

Writes the committed demo sample to `data/samples/` (2 episodes × 720 one-minute steps per scenario)
and regenerates `data/metadata/ground_truth_dag.json`.

```bash
python scripts/generate_dataset.py --episodes-per-scenario 50 --steps 720 --seed 42 --include-latent
```

Writes a larger dataset to `data/generated/` (git-ignored): observed telemetry, optional latent
states, per-episode scenario parameters and a provenance JSON.

### Validate the simulator

```bash
python scripts/validate_simulator.py --episodes-per-scenario 20 --seed 7
```

Regenerates `docs/validation_report.md` and CSV/JSON outputs in `data/generated/validation/`.

### Start the API

```bash
cd backend && uvicorn app.main:app --reload --port 8000
```

Interactive docs: <http://localhost:8000/docs> (Swagger) and <http://localhost:8000/redoc>.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness |
| GET | `/api/v1/simulator/scenarios` | scenarios, their context distributions, variable catalogue |
| POST | `/api/v1/simulator/generate` | generate telemetry (deterministic per seed) |
| POST | `/api/v1/simulator/intervene` | paired baseline vs `do()` experiment |
| POST | `/api/v1/simulator/compare` | rank candidate interventions on a shared baseline |
| POST | `/api/v1/evidence/action-study` | Phase 3 paired action study (ARR with t and bootstrap CIs) |
| GET | `/api/v1/optimizer/actions` | Phase 4 action catalogue and evidence-package status |
| POST | `/api/v1/optimizer/recommend` | Phase 4 decision (known / robust / weighted) with evidence trace |

```bash
curl -s -X POST localhost:8000/api/v1/optimizer/recommend -H 'content-type: application/json' -d '{"mode":"robust","scenarios":["COOLING_BLOCKAGE","PUMP_DEGRADATION"]}'
curl -s -X POST localhost:8000/api/v1/simulator/intervene -H 'content-type: application/json' -d '{"scenario":"COOLING_BLOCKAGE","interventions":[{"variable":"blockage_index","value":0.03,"start_step":360}],"n_episodes":10}'
```

### Start the console (Phase 5)

Requires Node.js ≥ 20. With the API running on port 8000:

```bash
cd frontend && npm ci && npm run dev
```

Open <http://localhost:5173>. To start both servers with one command:

```bash
scripts/run_demo.sh
```

The console reads `VITE_API_BASE_URL`, which defaults to `http://localhost:8000` (see
`frontend/.env.example`).

### Use the engine from Python

```python
from causaltwin.simulator import Intervention, compare_interventions, simulate_intervention

cmp = simulate_intervention(
    "COOLING_BLOCKAGE",
    [Intervention("coolant_command", 1.0, start_step=360)],
    n_episodes=20, seed=0,
)
print(cmp.baseline_risk, cmp.intervened_risk, cmp.absolute_risk_reduction, cmp.effect.ci95_low)
print([c for c in cmp.downstream_changes if c.changed])
baseline_df, intervened_df = cmp.baseline_frame(), cmp.intervened_frame()
```

---

## The model in one page

Full specification: [`docs/model_specification.md`](docs/model_specification.md).
Variables: [`docs/data_dictionary.md`](docs/data_dictionary.md). Code layout: [`docs/architecture.md`](docs/architecture.md).

* **Time:** 1 step = 1 minute; 720 recorded steps per episode after a 120-step warm-up.
* **Exogenous drivers:** diurnal ambient temperature, production-load setpoint, fault onset/rate
  schedules. Scenarios change only these distributions, never the equations.
* **Health states:** `pump_efficiency`, `blockage_index` (self-accelerating fouling), `bearing_wear`
  (monotone, load-dependent).
* **Cooling:** `Q = Q_max·u·η·(1−B)^1.5`; pump-curve pressure `P = P_s + h₀(uη)² − h₁(Q/Q_max)²`
  (blockage raises pressure, pump wear lowers it).
* **Thermal:** first-order energy balance `T_out → T_in + H / (c_w (Q + Q_p))` with τ = 8 min; heat
  `H = q_cu (I/I_rated)² + q_c·L`.
* **Mechanical:** current, vibration (ISO 10816-scaled) and bearing temperature driven by load and wear.
* **Controller:** proportional, rate-limited coolant command reacting to the previous outlet
  temperature, with an authority band of [0.40, 0.80]. This feedback loop is why naive correlation
  points the wrong way (below).
* **Risk:** `failure_risk = σ(β₀ + Σ w_k·softplus(exceedance_k))` = P(failure within 60 min);
  `failure_event` ~ Bernoulli(per-minute hazard), never fed back.

Ground truth: `data/metadata/ground_truth_dag.json` lists 26 contemporaneous and 11 lagged edges
(9 autoregressive, plus `outlet_temperature[t-1] → coolant_command` and
`operating_load[t-1] → bearing_wear`). It is generated from the equation registry. A test asserts
that every equation reads exactly its declared parents, so the graph cannot drift from the code.
**Causal-discovery code must not read this file.**

---

## Phase 1 results (from `docs/validation_report.md`, seed 7, 20 episodes/scenario)

**Scenario risk** (failure probability within 60 min):

| Scenario | Mean risk | Mean risk, last 2 h | 95th pct | Failure events / 12 h episode |
|---|---|---|---|---|
| NORMAL_OPERATION | 0.012 | 0.012 | 0.013 | 0.0 ¹ |
| COOLING_BLOCKAGE | 0.215 | 0.818 | 1.000 | 21.3 |
| PUMP_DEGRADATION | 0.025 | 0.074 | 0.062 | 0.2 |
| BEARING_WEAR | 0.147 | 0.566 | 0.933 | 3.6 |
| OVERLOAD_CONDITION | 0.225 | 0.375 | 0.696 | 4.4 |

¹ No event occurred in these 20 normal episodes; the implied expectation at ≈1.2 % hourly risk is ≈0.14 per
episode (seed 1 gives 0.2 per episode).

**Correlation is not causation, in data generated by this model.** Pooled over all scenarios,
`coolant_command` and `outlet_temperature` have Spearman ρ = **+0.98**, but the paired interventional
effect is **−19.5 °C per unit of command**: the controller opens the pump *because* the machine is
hot. (This is the Phase 1 interquartile do() contrast. Phase 3's sustained 30-episode study gives
−22.4 °C [−23.1, −21.6] per unit; the designs differ, the sign does not.) Pairs such as `vibration ↔ bearing_temperature` (ρ = 0.71) have **exactly zero** interventional
effect: they share causes (wear, load) but neither causes the other.

**Intervention ranking** (paired, interventions from step 360, absolute reduction of mean risk over
steps 360–720, 95 % CI across 20 episodes):

| Scenario | Best intervention | Baseline → intervened risk | ARR [95 % CI] | Notable |
|---|---|---|---|---|
| COOLING_BLOCKAGE | clean exchanger `do(blockage_index=0.03)` | 0.416 → 0.012 | 0.404 [0.312, 0.496] | `do(coolant_command=1.0)` **raises** risk to 0.638 (pump against a blockage over-pressurises the loop) |
| PUMP_DEGRADATION | replace pump `do(pump_efficiency=0.95)` | 0.038 → 0.012 | 0.026 [0.011, 0.042] | `do(coolant_command=1.0)` is a good stop-gap (ARR 0.021) |
| BEARING_WEAR | replace bearing `do(bearing_wear=0.05)` | 0.279 → 0.012 | 0.268 [0.173, 0.362] | load reduction to 0.5 helps partially (ARR 0.078) |
| OVERLOAD_CONDITION | `do(operating_load=0.65)` | 0.344 → 0.011 | 0.333 [0.250, 0.416] | extra cooling barely helps (ARR 0.008) |

The same action (more coolant) helps in one regime and harms in another. This is the kind of result
that intervention-based decision support exists to catch.

**Tests:** 101 passed, 0 failed at the end of Phase 1 (the full backend suite is now 302). The
Phase 1 suite covers:

* determinism, and episode identity independent of batch composition;
* schema, finiteness and physical ranges;
* recomputing every structural equation from recorded parents and noise (to 1e-12);
* declared-parents enforcement;
* local monotonicity of every mechanism and risk term;
* do-semantics: forced values, identical pre-intervention history, bit-identical non-descendants
  for 7 interventions, edge severing, and dynamics resuming after the window;
* downstream propagation along mechanical and thermal paths;
* dose–response curves for load, blockage, pump efficiency, wear and coolant command;
* risk reduction with CI > 0 for corrective interventions;
* scenario fault signatures, with Mann–Whitney tests against normal operation;
* event frequency matching the implied hazard (Poisson–binomial z-test);
* sensor-noise levels;
* API contract and error codes.

---

## Phase 2: causal discovery

Discovery (`backend/causaltwin/discovery/`) sees only the observed telemetry table: 14 variables,
grouped by episode. It never imports the simulator or reads the ground-truth file; tests enforce this
statically and at runtime. Scoring is done afterwards by `backend/causaltwin/evaluation/`.

* **Primary method:** PCMCI+ (Tigramite) with the ParCorr test, `tau_max = 1`, episodes passed as
  separate datasets (no lag pair crosses an episode boundary), Benjamini–Hochberg FDR over unique
  link hypotheses, `pc_alpha` chosen on a separate development seed without ground truth.
* **Nonlinear check:** PCMCI+ with GPDC on small windows, against ParCorr on the same data.
* **Baselines:** PC (Fisher-z, with and without temporal tiers) and GES (BIC) on a two-slice
  `(t-1, t)` sample, one transition per episode.
* **Experiments:** per-scenario vs pooled, sample size, measurement-noise ×1/×2/×4, early/middle/late
  windows, alpha/FDR, first differencing, a clearly labelled latent-state ORACLE ablation, and
  episode-subsample edge stability.

Install the optional extra (Tigramite is GPL-3.0; see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)):

```bash
pip install -e "backend[discovery]"
```

Run one discovery experiment (outputs in `data/generated/discovery/`, git-ignored):

```bash
python scripts/run_discovery.py --method pcmci-plus --test parcorr --episodes-per-scenario 50 --seed 42 --tau-max 1
```

Run the full benchmark (several hours on a laptop; `--workers` sets the process count):

```bash
python scripts/benchmark_discovery.py --episodes-per-scenario 50 --seed 42
```

### Headline results (seed 42, 50 episodes/scenario, all 90 benchmark cells completed)

| PCMCI+ ParCorr, pooled, 180,000 points | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Contemporaneous skeleton (19 true) | 17 | 14 | 2 | 0.55 | 0.89 |
| Lag 1 (11 true) | 10 | 42 | 1 | 0.19 | 0.91 |

* **SHD is 71.**
* **Contemporaneous orientation:** 5 correct, 3 reversed and 9 unresolved, mostly `x-x`
  conflicts in the near-deterministic thermal block.
* **Recall is high, precision is poor.** The false positives are *systematic*:
  * they grow with more data: SHD is 39–46 at 10 episodes/scenario and 80–84 at 100;
  * they grow with more sensor noise: SHD 71, 86 and 100 at ×1, ×2 and ×4;
  * 31 of the 57 edges that are stable across episode subsamples are false;
  * removing measurement noise (a labelled ORACLE ablation) halves the lag-1 false positives.
* **Two-slice PC with temporal tiers** is precise (0.68–0.91) but recovers only 24–41% of the
  49-edge two-slice graph.
* **GES** is denser and less precise.
* **GPDC** helps slightly on small subsets, but is about 1,500× slower.

Method and assumptions: [`docs/discovery_methodology.md`](docs/discovery_methodology.md).
Full results with edge counts: [`docs/discovery_results.md`](docs/discovery_results.md). Raw
benchmark outputs: [`docs/discovery_artifacts/benchmark_seed42_e50/`](docs/discovery_artifacts/benchmark_seed42_e50/).

---

## Phase 3: interventional causal evidence

The engine is `backend/causaltwin/estimation/`. It keeps three quantities apart and never mixes them:
* **observational association:** correlation in factual telemetry;
* **total interventional effect:** a paired `do()` contrast in the model;
* **direct effect / edge:** known only from the reference graph, and used only offline in
  `evaluation/`.

The estimation package never imports the ground truth; a test enforces this.

**What it does:**
* **Pulse experiment.**
  * Every one of the 14 variables is forced from its scenario-specific q20 to its q80 for one step at
    t = 360.
  * Low and high arms run on identical episodes (common random numbers; the pre-onset difference is
    0).
  * Responses are read at h ∈ {0, 1, 2, 5, 15, 30, 60} for 15 responses, 5 scenarios and 50 paired
    episodes.
  * Output: paired ATE, t- and bootstrap CIs (1,000 episode-level replicates), BH-adjusted q-values,
    and standardized effects.
* **Sustained action study.** Seven maintenance and operation templates (clean exchanger, replace
  pump or bearing, reduce load, force the coolant command) run from step 360 to the episode end. Each
  uses 30 paired episodes per scenario. Output: absolute risk reduction, scenario heterogeneity, and
  sample-size sensitivity.
* **Candidate edge audit.** The 96 Phase 2 candidates (pooled graph plus stability edges) are
  re-tested by intervention at h = lag. Each test is classed SUPPORTED / SCENARIO_DEPENDENT /
  TEMPORALLY_MISALIGNED / NO_INFLUENCE_DETECTED / INCONCLUSIVE.
* **Correlation vs intervention** on five variable pairs, in both directions.

```bash
python scripts/run_causal_evidence.py          # ~40 s, outputs in data/generated/causal_evidence/
python scripts/run_causal_evidence.py --smoke  # seconds, reduced sizes
python scripts/run_cmiknn_pilot.py             # optional nonlinear CI-test diagnostic
```

### Headline results

* **Matrix and reference graph agree.** Every non-zero response has a directed path in the reference
  graph, and every cell without a path is exactly 0 (2,710 / 4,570 cells, no exceptions).
* **Edge audit.** Of 131 tests (96 Phase 2 candidates; lag-0 candidates tested in both
  directions), 43 are `INTERVENTIONAL_INFLUENCE_SUPPORTED`, 6 scenario-dependent, 11 temporally
  misaligned and 71 show no influence.
* **What happens to the 85 Phase 2 false positives.**

  | Outcome of the intervention | Tests |
  |---|---:|
  | No influence | 54 |
  | Influence only at another lag | 9 |
  | Real but indirect | 18 |
  | Scenario dependent | 4 |

  No test classed as supported lacks a directed path. 22 of the 49 supported or scenario-dependent
  tests run through indirect paths only, though, so interventional support is **not** evidence of a direct edge.
* **Orientation.** All 18 true contemporaneous adjacencies are oriented correctly by intervention.
* **Per-scenario votes** come from the regenerated Phase 2 scenario graphs, which reproduce the
  stored metrics exactly. Agreement across scenarios is a strong prior but not proof: 25 of 33
  unanimous candidates are true adjacencies, and 0 of the 66 candidates found in two or fewer
  scenarios are.
* **CMIknn pilot.** On 1,200 points CMIknn is more conservative than ParCorr (1 false edge against 6,
  10 true edges against 16) and about 4,900× slower.
* **Each fault has a matching action, and it removes 76–97% of the risk.** But **raising the coolant
  command to 100% increases risk in COOLING_BLOCKAGE** by 0.22 [0.19, 0.25]. It cools the plant but
  over-pressurises the blocked exchanger. It helps in the pump and bearing scenarios.
* **Strong correlations can have no causal effect, or the opposite sign.** For example,
  coolant_command and outlet_temperature have Spearman ρ = +0.98, but the sustained do() effect is
  −22.4 °C per unit (feedback control). Vibration and bearing temperature have ρ = +0.71, and the
  effect is exactly 0 in both directions (a common cause).
* **Calibration is honest but imperfect.** The 95% intervals cover a 400-episode reference at 0.94
  where per-episode effects are well behaved (0.935 expected). Where they are heavy-tailed or
  zero-inflated, coverage is only about 0.80, and it is 0.70 in COOLING_BLOCKAGE. Rows are flagged
  with `interval_reliability`.

Method: [`docs/causal_effect_methodology.md`](docs/causal_effect_methodology.md). Results:
[`docs/causal_effect_results.md`](docs/causal_effect_results.md). Compact outputs and plots:
[`docs/causal_evidence_artifacts/`](docs/causal_evidence_artifacts/).

---

## Phase 4: scenario-aware intervention recommendation

Phase 4 decides what to do from interventional evidence. It never decides from correlation, and it
never invents costs, probabilities or limits.

* **Fresh, independent evidence.** Screening uses 100 paired episodes per scenario × action (seed
  9090). Flagged or sign-unresolved combinations are confirmed with 400 new episodes (seed 9191) and
  decided on those alone; the two stages are never pooled. Phase 3 seeds are refused.
* **Uncertainty that admits its limits.** Every estimate carries:
  - a t interval, an episode-bootstrap interval and a conservative envelope of both;
  - reliability flags: heavy tails, skew, zero inflation, t/bootstrap disagreement, wide intervals,
    and the scenario's documented Phase 3 under-coverage;
  - decision bounds widened 2× when reliability is reduced.
* **Three objectives.**
  - Known scenario: maximise the decision lower bound of the absolute risk reduction.
  - Robust: maximin over a plausible set.
  - Weighted: operator probabilities with a stated source, validated to sum to 1.
  Harm in any plausible scenario is never averaged away.
* **Explicit outcomes.** RECOMMENDED, CONDITIONAL_RECOMMENDATION, POSSIBLE_BENEFIT, REJECTED_HARMFUL,
  REJECTED_CONSTRAINT, ABSTAIN, and NO_ACTION_SUPPORTED, which selects `NO_INTERVENTION`.
* **Operator inputs only.**
  - Hard limits, with unit, source and rationale, are enforced only when supplied.
  - Model-alarm warnings are labelled as synthetic references, not safety limits.
  - A cost profile enables utility and Pareto analysis; without one, no saving is claimed.
* **Strict separation from evaluation.** The engine never imports the ground truth (checked by an
  AST test). Validation re-runs everything with an independent 1,000-episode reference.

```bash
python scripts/run_optimizer.py --weights COOLING_BLOCKAGE=0.6,PUMP_DEGRADATION=0.4 \
  --weights-source "illustrative operator input"            # ~15 s, outputs in data/generated/optimization/
python scripts/validate_optimizer.py --reference-episodes 1000   # ~25 s, evaluation only
```

### Headline results

* **The root-cause repair for each scenario is selected, as CONDITIONAL_RECOMMENDATION.**

  | Scenario | Action | Risk reduction | Decision lower bound |
  |---|---|---:|---:|
  | Cooling blockage | CLEAN_EXCHANGER | 0.42 | 0.39 |
  | Pump degradation | REPLACE_PUMP | 0.031 | 0.023 |
  | Bearing wear | REPLACE_BEARING | 0.28 | 0.24 |
  | Overload | REDUCE_LOAD_065 | 0.40 | 0.36 |

  None is RECOMMENDED, because every material estimate has reduced reliability: three scenarios
  have documented under-coverage, and pump degradation has heavy-tailed differences.
* **Normal operation → NO_ACTION_SUPPORTED.** No action reaches the 0.01 materiality threshold.
* **Opposite effects are never averaged away.** Forcing coolant to 90% or 100% helps in the pump
  and bearing scenarios. It is confidently harmful in cooling blockage (−0.07 and −0.21), so it is
  rejected in every robust or weighted request that includes blockage.
* **Validation (independent reference, never fed back).**
  - 16 of 16 selected actions are beneficial under the reference; maximum regret is 0.0007.
  - 4 of 4 harmful rejections are confirmed.
  - The decision bounds cover 100% of reference means.
  - No action variable is a direct parent of `failure_risk`. Every recommendation works through
    mediators, and none claims a direct edge.

Method: [`docs/optimization_methodology.md`](docs/optimization_methodology.md). Results:
[`docs/optimization_results.md`](docs/optimization_results.md). Compact outputs, traces and plots:
[`docs/optimization_artifacts/`](docs/optimization_artifacts/). Templates with null values:
[`docs/examples/`](docs/examples/).

> Result is conditional on the CausalTwin synthetic structural causal model. It is not an
> engineering safety certification or a guarantee of real-world operational benefit.

---

## Phase 5: Causal Intelligence Console

![CausalTwin console: known-scenario decision for cooling blockage](docs/screenshots/02_console_known_blockage.jpg)

`frontend/` is a React 19 + TypeScript + Vite + Tailwind application. Its job is to make one idea
obvious: CausalTwin does not stop at predicting that a compressor is at risk. It investigates the
mechanisms, tests interventions, measures how uncertain each effect is, and explains which action is
defensible under the stated operating conditions.

* **Everything shown comes from the API.**
  * The pages use `/health`, `/simulator/scenarios`, `/simulator/generate`, `/optimizer/actions`
    and `/optimizer/recommend`.
  * There is no mock data, cached fallback, invented KPI, chatbot or generated explanation.
  * HTTP 422 reasons, 503 (no evidence package) and an unreachable API are each rendered
    explicitly, and a failed request clears the previous result.
* **Decision console.**
  * **Modes:** known scenario (exactly one), robust maximin (two or more) and probability-weighted.
    Weighted mode takes operator percentages with a live total; submission is blocked until the
    total is exactly 100% and a source is given, and equal weights are never filled in.
  * **Results:**
    * a decision summary that keeps the point estimate, the conservative envelope and the decision
      lower bound visually distinct;
    * a baseline-vs-intervened risk chart;
    * a sortable ranking of all seven actions plus *no intervention*;
    * a warnings panel that separates statistical flags, model-reference warnings and operator
      hard limits;
    * the backend's reasoning trace, verbatim, with the structured evidence behind each stage.
* **Policy sandbox.** Runs the same configuration with the default and a modified decision policy
  (materiality threshold, reduced-reliability inflation) and reports what changes. It is labelled a
  policy experiment, not evidence.
* **Overview, telemetry and methodology.**
  * An overview with a cooling-loop diagram of the *designed* mechanisms.
  * Synthetic telemetry charts generated on request.
  * A static methodology page that works offline, including *What CausalTwin Does Not Claim*.
* **Small additive API change.** `RecommendResponse` now also returns:
  * `action_cells`, the per-scenario evidence behind every ranked action;
  * `all_model_warnings`.

  No decision rule, equation, action or committed result changed.

| | |
|---|---|
| ![Ranked alternatives](docs/screenshots/03_alternatives.jpg) | ![Warnings](docs/screenshots/04_warnings.jpg) |
| ![Robust maximin](docs/screenshots/07_console_robust.jpg) | ![Policy sandbox](docs/screenshots/09_policy_sandbox.jpg) |
| ![Overview](docs/screenshots/06_overview_decision.jpg) | ![Telemetry](docs/screenshots/10_telemetry.jpg) |

```bash
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
cd frontend && npm run test:e2e     # contract smoke test, needs the API on :8000
```

**Demo workflow:**
1. Run `scripts/run_demo.sh` and open <http://localhost:5173>.
2. In the Decision Console, choose *Known scenario → Cooling blockage* and run it. Clean heat
   exchanger is a conditional recommendation, and forcing the coolant command is rejected as
   harmful.
3. Switch to *Robust* with blockage + pump. The worst case is pump degradation, with a lower bound
   of +0.0025.
4. Switch to *Weighted* at 60/40, with a source.
5. In the Policy Sandbox, choose *Known → Pump degradation* and raise materiality to 0.05. The
   decision changes to ABSTAIN.
6. Generate a blockage episode on the Telemetry page.

Architecture, screens, tests and limitations: [`docs/phase5_frontend.md`](docs/phase5_frontend.md).

---

## Deployment (Render, $0/month)

The demo is live on Render's free tier at **<https://causal-twin.onrender.com>** (API: <https://causaltwin-api-tpmw.onrender.com>). Setup:

- the API runs as a **Free web service**, defined by [`render.yaml`](render.yaml)
  (Python 3.12.11, pinned by [`.python-version`](.python-version));
- the console runs as a free **Static Site** (`frontend/`, `npm ci && npm run build`, publish
  `dist`, `VITE_API_BASE_URL` set to the API URL).

The API serves the committed evidence package. No database, disk or worker is needed. Measured peak
memory is about 157 MB against the 512 MB limit. A Free service sleeps after 15 minutes idle and
takes about a minute to wake.

The full guide is [`docs/deployment_render.md`](docs/deployment_render.md). It covers dashboard
steps, the order in which to set the two URLs, CORS (`CAUSALTWIN_CORS_ORIGINS` as a JSON array),
the public-demo request limits, and troubleshooting. Verify the live deployment with:

```bash
python scripts/smoke_test_deployment.py https://causaltwin-api-tpmw.onrender.com --origin https://causal-twin.onrender.com
```

---

## Repository layout

```
backend/causaltwin/   scientific engine (simulator/, data/, utils/)  — no web dependencies
backend/causaltwin/discovery/   Phase 2 discovery (observed telemetry only)
backend/causaltwin/estimation/  Phase 3 interventional evidence (no ground-truth access)
backend/causaltwin/optimization/  Phase 4 recommendation engine (no ground-truth access)
backend/causaltwin/evaluation/  scoring against the ground truth (Phases 2–4), benchmark runner
backend/app/          FastAPI service (thin adapter)
backend/tests/        pytest suite
frontend/             Phase 5 console (React + TypeScript + Vite + Tailwind); src/{api,domain,hooks,components,features}
scripts/              generate_dataset.py, validate_simulator.py, run_discovery.py, benchmark_discovery.py,
                      run_causal_evidence.py, run_cmiknn_pilot.py, regenerate_scenario_graphs.py,
                      run_optimizer.py, validate_optimizer.py, run_demo.sh (API + console),
                      smoke_test_deployment.py (checks a local or Render deployment)
data/samples/         committed demo telemetry (observed + latent + contexts + metadata)
data/metadata/        ground_truth_dag.json (evaluation only)
data/generated/       large generated datasets, validation and discovery outputs (git-ignored)
docs/discovery_artifacts/  committed compact Phase 2 benchmark outputs
docs/causal_evidence_artifacts/  committed compact Phase 3 outputs and plots
docs/optimization_artifacts/  committed Phase 4 evidence package (served by the API), traces, plots
docs/examples/        null-valued cost-profile and hard-limit templates (no invented values)
docs/screenshots/     Phase 5 console screenshots
docs/                 model_specification.md, data_dictionary.md, architecture.md, validation_report.md
render.yaml           Render Blueprint (free API web service); see docs/deployment_render.md
```

Configuration is environment-driven (`CAUSALTWIN_*`, see `.env.example`); no secrets are needed.

---

## Limitations and open risks

* **Synthetic only.** Equations are physically motivated but not fitted to a real machine; the
  coefficients and alarm thresholds are engineering-style choices, documented with a calibration log
  in the specification.
* **Hard interventions only.** `do(X = constant)` on a time window. There are no soft, shift or
  policy interventions yet.
* **Failure events are non-absorbing.** An event is recorded but the episode continues with
  unchanged physics. Survival-style evaluation will need absorbing events or episode termination.
* **Noise model.** Independent Gaussian structural and sensor noise, with no sensor drift, missing
  data or outliers. That makes discovery easier than on real data.
* **Single asset, one-minute resolution, fixed graph.** There are no regime-dependent structural
  changes. Scenarios change exogenous context only.
* **Uncertainty.** Confidence intervals cover simulator Monte Carlo variation only, not model
  (epistemic) uncertainty.
* **Some effects are hard to detect.** Several risk edges have small effects within typical operating
  ranges because the logistic model is flat there. Discovery methods may miss them from
  observational data; this is a property of the data, not a bug.
* **The console does not diagnose.** The operator chooses the scenario or supplies the
  probabilities. The interface does not yet expose cost profiles or hard limits, and its process
  diagram shows the designed mechanisms, not the discovered graph.
* **Pump degradation is a mild fault** (≈ 6× normal late-episode risk versus 30–70× for the others),
  because the loop keeps cooling margin.

## Roadmap

* **Phase 2 (done):** causal discovery on observed telemetry with PCMCI+ (ParCorr, GPDC) and PC/GES
  baselines, benchmarked against the ground truth; see the Phase 2 section.
* **Phase 3 (done):** interventional evidence: pulse response matrix, sustained action study,
  Phase 2 candidate audit, correlation vs intervention, interval calibration; see the Phase 3 section.
* **Phase 4 (done):** scenario-aware recommendation over the seven action templates: confirmatory
  experiments, reliability diagnostics, known / robust / weighted objectives, abstention, hard
  limits, model-alarm warnings, operator cost and Pareto analysis, decision traces and API; see the
  Phase 4 section.
* **Phase 5 (done):** the Causal Intelligence Console: decision configuration, evidence-backed
  results, warnings, policy sensitivity, telemetry and methodology; see the Phase 5 section.
* **Next:** scenario diagnosis from telemetry, operator cost/limit entry in the console, and soft or
  continuous interventions.
