# CausalTwin

**Causal digital twin of an industrial compressor cooling loop** — SNH'26 (SpectoV National
Hackathon), Track 1, problem statement SNH-AI-01.

CausalTwin goes beyond failure prediction: it is built to discover causal structure, tell correlation
apart from interventional causality, simulate what-if interventions and recommend the ones that
actually reduce failure risk.

**This repository currently contains Phase 1 and Phase 2.** Phase 1 is the ground-truth engine
that the rest of the product is evaluated against. Phase 2 is a causal-discovery engine that learns a
graph from *observed* telemetry only, plus a benchmark that scores it against the Phase 1 ground truth
(see [Phase 2](#phase-2-causal-discovery)).

* A **structural causal model (SCM)** of a compressor with its cooling loop: 16 variables, explicit
  nonlinear structural equations, lagged thermal/mechanical dynamics and a feedback controller.
* **Five operating scenarios** (normal, cooling blockage, pump degradation, bearing wear, overload)
  that produce reproducible multivariate telemetry.
* A **known ground-truth causal graph** derived from the equations and stored separately for
  evaluation only.
* A real **do-operator**: interventions replace structural equations; baseline and intervened runs
  share every exogenous noise draw, so their difference is the intervention's effect on that exact episode.
* A **FastAPI** service and **101 automated tests** that check scientific properties rather than
  only checking that functions run.

> All effects reported here are exact *for the synthetic twin*. They are not claims about any real
> compressor.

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

```bash
curl -s -X POST localhost:8000/api/v1/simulator/intervene -H 'content-type: application/json' -d '{"scenario":"COOLING_BLOCKAGE","interventions":[{"variable":"blockage_index","value":0.03,"start_step":360}],"n_episodes":10}'
```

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
hot. Pairs such as `vibration ↔ bearing_temperature` (ρ = 0.71) have **exactly zero** interventional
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

**Tests:** 101 passed, 0 failed (`cd backend && python -m pytest`). The suite covers:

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

## Repository layout

```
backend/causaltwin/   scientific engine (simulator/, data/, utils/)  — no web dependencies
backend/causaltwin/discovery/   Phase 2 discovery (observed telemetry only)
backend/causaltwin/evaluation/  Phase 2 scoring against the ground truth, benchmark runner
backend/app/          FastAPI service (thin adapter)
backend/tests/        pytest suite
scripts/              generate_dataset.py, validate_simulator.py, run_discovery.py, benchmark_discovery.py
data/samples/         committed demo telemetry (observed + latent + contexts + metadata)
data/metadata/        ground_truth_dag.json (evaluation only)
data/generated/       large generated datasets, validation and discovery outputs (git-ignored)
docs/discovery_artifacts/  committed compact Phase 2 benchmark outputs
docs/                 model_specification.md, data_dictionary.md, architecture.md, validation_report.md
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
* **Pump degradation is a mild fault** (≈ 6× normal late-episode risk versus 30–70× for the others),
  because the loop keeps cooling margin.

## Roadmap

* **Phase 2 (done):** causal discovery on observed telemetry with PCMCI+ (ParCorr, GPDC) and PC/GES
  baselines, benchmarked against the ground truth; see the Phase 2 section.
* **Phase 3:** effect estimation from observational data, compared with simulator ground truth;
  uncertainty quantification.
* **Phase 4:** intervention optimisation over actionable variables, evidence reporting, and a frontend.
