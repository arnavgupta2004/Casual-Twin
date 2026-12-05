# Phase 2: causal-discovery methodology

**Research question.** Can the causal structure of the compressor cooling loop be recovered from
observed sensor telemetry alone, without knowing its ground-truth graph?

This document describes the experiment: what goes in, what the algorithms do, how results are
scored, and which assumptions are likely to fail on this system. Actual numbers are in
[`discovery_results.md`](discovery_results.md).

---

## 1. Separation between discovery and evaluation

```
 simulator (Phase 1) ──► observed telemetry table ──► causaltwin.discovery ──► discovered graph
                                                                                     │
 ground truth (Phase 1 registry / ground_truth_dag.json) ──► causaltwin.evaluation ◄─┘  (scoring only)
```

* `causaltwin/discovery/` takes a telemetry `DataFrame` (or CSV) and nothing else. It does not
  import `causaltwin.simulator`, `causaltwin.evaluation`, `causaltwin.data` or `app`, and it does
  not mention the ground-truth file.
* `tests/test_discovery_separation.py` enforces this in three ways:
  * an AST check of every discovery module's imports and string constants;
  * a subprocess check that running PCMCI+ and PC loads no simulator, evaluation or data module;
  * a source-order check that in `run_cell` the reference graph is loaded only after `discover()`
    returns.
* `causaltwin/evaluation/` is the only code that reads the ground truth. It also generates data for
  the noise and latent ablations, because those need simulator internals.
* `scripts/run_discovery.py` refuses to run on a `*_latent*` CSV.
* No discovery run uses link assumptions, priors, tiers derived from the model, or the simulator
  coefficients.

## 2. Data

### Variables

Discovery uses 14 continuous channels, always in this order:

1. `ambient_temperature`
2. `operating_load`
3. `coolant_command`
4. `pump_efficiency`
5. `blockage_index`
6. `bearing_wear`
7. `inlet_temperature`
8. `motor_current`
9. `heat_generation`
10. `effective_coolant_flow`
11. `coolant_pressure`
12. `outlet_temperature`
13. `vibration`
14. `bearing_temperature`

Excluded columns:

* `failure_risk`: a deterministic function of the hidden state, not a measured sensor.
* `failure_event`: binary, so unsuited to continuous CI tests.
* Metadata columns `episode_id`, `scenario`, `timestep` and `time_minutes`.

`scenario` is used only to group or stratify data, never as a feature. Asking for any excluded
column as a feature raises `TelemetryValidationError`.

**Induced reference graph.** Removing `failure_risk` and `failure_event` cannot create hidden
confounding among the 14 variables, because both are sinks (a test checks this). The reference
graph is therefore the Phase 1 graph restricted to the 14 variables:

* **19 contemporaneous edges**;
* **11 lag-1 edges**: 9 autoregressive, plus `outlet_temperature[t-1] → coolant_command` and
  `operating_load[t-1] → bearing_wear`;
* no links at lag ≥ 2.

### Episodes stay separate

`prepare_episodes` handles each episode as follows:

1. Group rows by `episode_id`.
2. Sort them by `timestep`.
3. Check that:
   * all columns are present;
   * values are numeric and finite;
   * each episode has exactly one scenario;
   * no timestep is duplicated or missing;
   * the episode has the expected 720 steps.

Every failure raises an error; no row is ever dropped silently.

Each episode becomes its own `(T, 14)` array. All arrays go to Tigramite as a dictionary with
`analysis_mode="multiple"`, so lagged pairs are only formed *within* an episode. A test builds
Tigramite's lagged design matrix and checks that it contains no pair joining the last step of one
episode to the first step of the next.

### Preprocessing

* **Pooled z-scoring** (the default): one mean and one SD per variable, computed over all analysed
  episodes together.
  * Per-episode normalisation is deliberately not offered, because it would erase between-episode
    differences such as fault severity, load level or season.
  * Partial correlations are invariant to this affine map, so ParCorr results do not depend on it.
    It only conditions the numerics, including the GP kernels in GPDC.
* **Windowing:** an optional contiguous `[start, stop)` timestep range per episode.
* **First differences:** a *sensitivity experiment only*.
  * It changes the question from "what causes the level of Y" to "what causes the change in Y".
  * Monotone health states (wear, fouling) become near-constant drifts plus sensor noise.
  * Differences are taken within each episode; the first step is dropped, never bridged across
    episodes.

## 3. Primary method: PCMCI+ with ParCorr

**Implementation:** `tigramite 5.2.10.1`, `PCMCI.run_pcmciplus`, wrapped in
`causaltwin/discovery/pcmci_plus.py`.

| Setting | Value | Why |
|---|---|---|
| `tau_min`, `tau_max` | 0, 1 | Searches contemporaneous and lag-1 links. The simulator is first-order, but this is a modelling assumption, not ground truth: a one-minute sampling grid is the natural first choice. |
| CI test | `ParCorr(significance="analytic")` | Linear partial correlation with a t-test. Fast enough for 10⁵ to 10⁶ time points. |
| `pc_alpha` | chosen on development data (below) | |
| `contemp_collider_rule` | `majority` | With `conflict_resolution=True`, this makes PCMCI+ order-independent. |
| `max_conds_dim` | none | No cap on conditioning-set size. |
| Link assumptions | none | No prior or constraint is given. |
| FDR | Benjamini–Hochberg post-hoc pruning (below) | |

### Choosing `pc_alpha` without the ground truth

We use Tigramite's built-in selection: `run_pcmciplus(pc_alpha=[0.001, 0.005, 0.01, 0.05])`.

* For each candidate alpha, it takes one DAG from the returned equivalence class, fits it, and
  scores it with ParCorr's model-selection criterion (AIC).
* The selection runs on **development episodes** (seed 1001), which are disjoint from the
  evaluation episodes (seed 42).
* The ground truth is never consulted.

The `alpha` experiment re-runs the evaluation data at every candidate. This is *report-only*,
showing how sensitive the result is to the choice; it is not used to pick the value.

This criterion is known to favour denser graphs at large sample sizes. If it picks the largest
candidate, that is a property of the criterion, and we report it as such.

### False-discovery control

Tigramite's `fdr_method` argument to `run_pcmciplus` only rewrites the returned `p_matrix`; the
graph is still thresholded at `pc_alpha`. Its helper also counts each contemporaneous pair twice.
We therefore:

1. Run PCMCI+ with `fdr_method="none"`.
2. Compute Benjamini–Hochberg q-values over the **unique** hypotheses (each unordered lag-0 pair
   once, each ordered lagged link once) using `scipy.stats.false_discovery_control`.
3. Remove adjacencies with q > `pc_alpha`. The orientation marks of the remaining links are kept
   exactly as PCMCI+ produced them.

Two caveats:

* Orientations were derived on the *unpruned* skeleton.
* PCMCI+ p-values are the maximum over the conditioning sets tested, so this is a heuristic FDR
  control, not an exact guarantee.

Both the pruned graph (primary) and the unpruned graph are evaluated and reported.

### Reading PCMCI+ output

Edge marks are preserved exactly as Tigramite returns them:

| Mark | Meaning | Recorded as |
|---|---|---|
| `graph[i,j,τ] = "-->"`, τ > 0 | `X^i_{t−τ} → X^j_t` (lagged links are oriented by time order) | `directed` |
| `graph[i,j,0] = "-->"` and `graph[j,i,0] = "<--"` | contemporaneous `X^i_t → X^j_t` | `directed` |
| `"o-o"` (symmetric) | adjacency found; orientation not identifiable within the Markov equivalence class | `unoriented` |
| `"x-x"` (symmetric) | orientation rules conflicted | `conflicting` |

The parser rejects asymmetric contemporaneous marks. `p_matrix` and `val_matrix` describe the
*adjacency*, not the direction. The `partial` type exists in the schema but PCMCI+ does not emit
it.

## 4. Second experiment: PCMCI+ with GPDC

**GPDC** (Tigramite's `GPDC(significance="analytic")`) is a nonlinear CI test. It removes the
conditioning set from X and from Y by Gaussian-process regression (scikit-learn), then tests the
residuals with distance correlation (`dcor`).

**Cost.** A GP fit is roughly O(T³), and the distance-correlation null distribution is simulated
once per sample size. We measured about 0.3 s per test at T = 800, and 30 s for a complete PCMCI+
run on 400 time points. Running GPDC on the primary dataset (180,000 time points) is not feasible.

**Configuration.**

* Data: 1 episode per scenario, timesteps 300–500, for 1,000 time points per run, pooled over the
  5 scenarios. There are 2 replicates with independent seeds.
* `gpdc_max_samples` (default 2,500) refuses oversized runs instead of silently truncating them.
* **Comparison:** PCMCI+/ParCorr runs on the *identical* subset (`parcorr_matched_*`). The
  comparison is therefore matched; it is never GPDC on 1,000 points against ParCorr on 180,000.

## 5. Comparative baselines: two-slice PC and GES (causal-learn 0.1.4.8)

Ordinary PC and GES assume i.i.d. rows, which consecutive time steps are not. We therefore build
**one transition per independent episode**:

* Take a fixed step t = 360, the middle of the episode, well after warm-up.
* Each row holds the 14 variables at `t−1` and at `t`, giving 28 columns.
* Rows are standardised.
* Each episode contributes exactly one row, so rows are independent.

Runs are made **separately per scenario** and also pooled, at 50 and 200 episodes per scenario.

| Method | Configuration |
|---|---|
| PC | Fisher-z, α = 0.01, `stable=True` |
| PC with tiers | as above, plus background knowledge forbidding any `[t] → [t−1]` edge. This uses the clock, not the ground truth. |
| GES | `local_score_BIC` (Gaussian BIC, causal-learn default penalty). causal-learn's GES has no background-knowledge interface. |

**Reference:** the two-slice unrolled graph with 49 edges:

* 19 contemporaneous edges in the `t−1` slice;
* 19 contemporaneous edges in the `t` slice;
* 11 cross-slice edges.

It is built in the evaluation module from the induced 14-variable truth, and a test checks it
against the Phase 1 graph.

**Caveat.** Variables in the `t−1` slice have unobserved parents at `t−2`. They can therefore look
dependent through shared history: latent confounding that the baseline cannot model. This is one
reason PC and GES are comparative baselines, not the primary method.

## 6. Metrics (`causaltwin/evaluation/graph_metrics.py`)

Contemporaneous and lagged results are always reported separately, never as one combined score.

**Contemporaneous skeleton** (unordered pairs, 19 true):

* TP, FP and FN;
* precision, recall and F1;
* skeleton errors = FP + FN.

**Contemporaneous orientation** (true-positive adjacencies only). Each TP adjacency gets exactly one
status: correct, reversed, unoriented, conflicting, bidirected or partial.

* **coverage** = (correct + reversed) / TP;
* **accuracy** = correct / (correct + reversed). It is undefined, not 0, when nothing is oriented.
* An unresolved edge is **not** counted as a wrongly oriented edge.
* Separately, we count all predicted unoriented and conflicting edges, including those that are
  false positives.

**Lagged links** (per lag):

* TP, FP, FN, precision, recall, F1;
* directed errors = FP + FN;
* recall split into autoregressive (9 true) and cross-variable (2 true) links;
* FPs split the same way;
* every link at a lag beyond the true maximum lag is a false positive.

**SHD** (structural Hamming distance), CPDAG convention:

SHD = contemporaneous FP + FN + (TP contemporaneous adjacencies not oriented exactly as in the truth) + lagged FP + FN.

Reversed, unoriented and conflicting TP edges each add 1. SHD therefore *does* penalise unresolved
edges, while orientation accuracy does not. Both are reported.

**Two-slice graphs** are scored with the same metrics, overall and per block: previous slice,
current slice and cross-slice. An edge pointing backwards in time counts as a reversed orientation.

## 7. Edge stability (`causaltwin/evaluation/bootstrap.py`)

* **Resampling unit:** the episode, never the time row.
* **Default scheme:** 20 subsamples of 50 % of the episodes, drawn without replacement and
  stratified by scenario, from the same evaluation data as the primary run. A with-replacement
  bootstrap is implemented but not used for headline numbers: duplicated episodes would make the
  CI tests over-confident.
* **Recorded for each edge:**
  * adjacency frequency;
  * forward, backward, unoriented and conflicting frequency.
* **Classes:**
  * stable: ≥ 0.8;
  * unstable: [0.2, 0.8);
  * rare: < 0.2.
* **Outputs:** the CSV table, plus 14 × 14 frequency matrices per lag for heatmaps.
* **Order of operations:** ground-truth membership is attached after all resamples have run.
* **Caveat:** 50 % subsamples are smaller than the full data. Frequencies therefore describe
  stability at half the sample size, and are conservative for weak edges.

## 8. Experiments (`scripts/benchmark_discovery.py`)

| Experiment | Data | Purpose |
|---|---|---|
| alpha_select | 10 episodes/scenario, dev seed 1001 | choose `pc_alpha` without ground truth |
| primary | 50 episodes/scenario, pooled, seed 42 | headline result |
| scenario | each scenario alone (same 50 episodes) | heterogeneity and fault-specific structure |
| stability | 20 × 50 % episode subsamples of the primary data | edge stability |
| sample_size | 10 / 25 / 50 / 100 episodes per scenario, 2 independent seeds each | learning curve |
| noise | sensor-noise SD ×1, ×2, ×4 | measurement-noise sensitivity |
| window | timesteps 0–240, 240–480, 480–720 | temporal non-stationarity |
| alpha | all candidates × {BH, none} on the evaluation data | report-only sensitivity |
| difference | first differences | different causal question; sensitivity only |
| latent | latent (noise-free) states | **ORACLE / NO-MEASUREMENT-NOISE ABLATION**, an upper bound and never a primary result |
| gpdc | GPDC vs ParCorr on identical 1,000-point subsets | nonlinear vs linear CI test |
| static | two-slice PC (with and without tiers) and GES, per scenario and pooled, 50 and 200 episodes | static baselines |

**Noise sensitivity details.** Each episode's latent trajectories are re-observed using the same
standard-normal sensor-noise draws z:

`observed_k = clip(latent + k · σ_sensor · z, physical range)`

* k = 1 reproduces the default telemetry bit-for-bit (tested).
* `coolant_command` has σ = 0 and is unchanged.
* The committed sample and any previously generated files are never modified.

**Temporal windows** come from the same episodes, so they are *not* independent resamples. They
show how stable relationships are across operating regimes (early, middle and late fault
progression).

## 9. Assumptions, and why they may fail here

* **Causal sufficiency.** All common causes of the analysed variables must be observed. Violations
  in this system:
  * The scenario-level exogenous schedules (load setpoint, ambient target, degradation rates) drive
    several variables and are not among the 14.
  * They act through observed variables (`operating_load`, `ambient_temperature`, the health
    states), so the *latent* model is sufficient.
  * **Measurement noise breaks sufficiency in the observed data.** The noise-free value of each
    variable is a hidden common cause of its sensor reading and of its children. Conditioning on
    a noisy reading cannot fully block a path, which produces extra edges, such as spurious
    autoregressive links for variables whose latent value has none.
* **Causal Markov condition.** It holds for the latent SCM by construction. For the observed data it
  holds only approximately, for the reason above.
* **Faithfulness.** Every true edge must leave a detectable dependence. Weak or near-cancelling
  edges violate it in finite samples:
  * Several relationships are nearly deterministic. `heat_generation` is almost an exact function
    of `motor_current` and `operating_load`; `coolant_pressure` follows the pump curve. Conditioning
    on a near-deterministic child can screen off a true parent. We reproduced this on a toy
    process while writing the tests.
  * Health states change very slowly within an episode, so their effects are mostly visible
    between episodes.
* **Stationarity.** PCMCI+ assumes the causal graph and the noise are stationary. The equations are
  fixed, but the system is not stationary:
  * Fault states drift monotonically and blockage grows on itself.
  * Load setpoints change piecewise.
  * Ambient temperature follows a daily cycle.
  * The controller saturates at its authority limits.
  * Marginal and conditional distributions therefore change across the episode. The window
    experiment measures this.
* **Linearity (ParCorr).** The structural equations contain nonlinear terms:
  * flow ∝ (1 − B)^1.5;
  * a quadratic pump curve;
  * I² copper losses;
  * a saturating controller.
  ParCorr detects only the linear part of these dependencies. GPDC removes that assumption, but at
  a sample size about 180 times smaller.
* **Autocorrelation.** Strong autocorrelation (time constants of 8–20 minutes, slow health states)
  shrinks the effective sample size. MCI conditioning on lagged parents is meant to correct this,
  but only if the parent sets are found correctly.
* **Feedback control.** The loop coolant_command → flow → outlet temperature → coolant_command
  (lag 1) is acyclic in the time-unrolled graph, and PCMCI+ handles it in principle. In practice,
  the controller ties the command to temperature, which creates strong correlations that point the
  "wrong" way (Phase 1 found Spearman ρ = +0.98 against an interventional effect of −19.5 °C per
  unit of command).
* **Scenario heterogeneity.** Pooling scenarios mixes different exogenous regimes. If one graph
  holds in every scenario (it does here: scenarios change only distributions), pooling is valid and
  adds variation. It can still create dependencies through shared drifts. JPCMCI+, which models
  context explicitly, was investigated (`tigramite.jpcmciplus.JPCMCIplus` exists in 5.2.10.1) but
  not implemented: it needs explicit context and dummy nodes, which would make the scenario a model
  variable. This is left as an extension.
* **Why some contemporaneous edges stay unoriented.** With lag-0 links only identifiable up to the
  Markov equivalence class, an edge X — Y with no unshielded collider and no orientation forced by
  lagged information stays `o-o`. Conflicting collider evidence produces `x-x`. Both are honest
  outcomes, not errors.
* **Synthetic recovery is not real-world validation.** The reference graph is known because we
  wrote the equations. Recovering it shows that the method can work under these data-generating
  assumptions. It is not evidence about any real compressor, where the variables, sampling, noise,
  sensors and hidden causes would differ.
