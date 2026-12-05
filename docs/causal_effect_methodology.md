# Phase 3 methodology: interventional causal evidence

Phase 3 runs controlled `do()` experiments on the Phase 1 digital twin. It measures how a change to
one variable propagates through the plant, estimates paired effects with episode-level uncertainty,
and uses the experiments to audit the relationships that Phase 2 discovered from observational data.
Results are in [`causal_effect_results.md`](causal_effect_results.md).

> Everything here is conditional on the synthetic structural causal model. An intervention result
> says how *this model* responds. It is not evidence that a physical compressor would respond the
> same way.

## 1. Three quantities that are never mixed

| Quantity | What it is | Where it appears |
|---|---|---|
| **Observational association** | Pearson/Spearman correlation or OLS slope in observed telemetry of factual runs | `observational_*` columns of `association_vs_intervention.csv` |
| **Total interventional effect** | Change in Y after externally setting X, through *every* causal path: direct, mediated, lagged feedback | every `effect_*` column; `effect_type = total_interventional_response` or `total_effect_on_window_mean_failure_risk` |
| **Direct causal effect** | The effect through one structural edge X → Y alone | *not estimated*. Whether a direct edge exists is checked only offline against the ground truth (§8) |

A nonzero total effect does not prove a direct edge. For example, `do(coolant_command)` changes
`outlet_temperature` at the same step, but only through `effective_coolant_flow`: the reference graph
has no `coolant_command → outlet_temperature` edge. No output labels a total effect as a direct
coefficient. Edge stability (Phase 2) is treated as a reason to test a relationship, never as
evidence that it is causal.

## 2. Separation of layers

| Layer | Package | May read the ground truth? |
|---|---|---|
| Simulation | `causaltwin.simulator` (Phase 1, unchanged) | it *is* the model |
| Discovery | `causaltwin.discovery` (Phase 2) | no |
| Estimation | `causaltwin.estimation` (Phase 3) | **no** |
| Evaluation | `causaltwin.evaluation` | yes, after estimation has finished |

The estimation package uses the simulator only as an experimental system. It builds episodes
(`build_batch`), applies `do()` interventions (`DigitalTwin.simulate`, `simulate_intervention`), and reads
the resulting trajectories. It never imports `causaltwin.simulator.graph` or
`causaltwin.simulator.structural_equations`, and it never reads `ground_truth_dag.json` or the
`is_ground_truth_descendant` / `downstream_changes` fields that `simulate_intervention` computes
internally. Tests check this statically, with an AST scan of every estimation module. The candidate
loader reads only the discovery columns of the Phase 2 files. A test opens the files through a spy and
also scrambles the ground-truth columns, then checks the candidates do not change.

## 3. Variables and scenarios

* **Sources:** the 14 continuous discovery variables. `failure_risk` and `failure_event` are never
  sources.
* **Responses:** the same 14, plus `failure_risk` as a downstream outcome. `failure_event` is a sampled
  indicator and is not used.
* **Scenarios:** all five (`NORMAL_OPERATION`, `COOLING_BLOCKAGE`, `PUMP_DEGRADATION`, `BEARING_WEAR`,
  `OVERLOAD_CONDITION`). Every effect is estimated separately per scenario.

## 4. Pulse experiment

**Levels.**
* A separate calibration dataset is simulated with seed 7001, 20 episodes per scenario, and is never
  used for estimation.
* For each scenario and source, the low and high levels are the 20th and 80th percentiles of that
  source in the *observed* calibration telemetry. They are checked against the physical range in the
  variable catalogue.
* A level pair is marked `degenerate` if the two quantiles coincide. That would happen, for example,
  for a saturated controller output, and the source is then skipped for that scenario. No pair was
  degenerate in the default run.
* Levels are recorded in `intervention_levels.csv` and `run_metadata.json`.
* Levels are not derived from the ground-truth graph.

**Design.** Each pair of arms is simulated on the same episodes:

```
Intervention(variable=X, value=low,  start_step=360, end_step=361)   # arm L
Intervention(variable=X, value=high, start_step=360, end_step=361)   # arm H
```

Both arms run on **the same batch**: same scenario, episode ids, seed, exogenous context, structural
noise and measurement noise. During the pulse step, X's structural equation is replaced by the
constant. From step 361 it resumes its own mechanism, starting from the forced value, so a pulse on a
slow state (wear, fouling) can persist.

**Pairing check.**
* Before the onset both arms must be bit-for-bit identical, in latent and observed values, for every
  variable. `check_pairing` raises otherwise.
* The default run recorded a maximum pre-onset difference of exactly 0.
* A second check comes from the evaluation layer. Every target that the pulse cannot reach (no directed
  path in the time-unrolled reference graph) has an exactly zero difference in every episode. This
  holds in all cells (§8).

**Responses.** For every target Y and horizon h ∈ {0, 1, 2, 5, 15, 30, 60} steps after the pulse:
`D_i(X→Y, h) = Y_i(360+h | arm H) − Y_i(360+h | arm L)`.
* `view = latent` holds the true structural values. They are used for all classifications.
* `view = observed` holds sensor readings. Measurement noise is shared between arms, so the observed
  difference equals the latent difference except where a reading is clipped at a physical bound. In
  this run the observed and latent tables have identical status counts.
* At h = 0, the source's own row is the imposed contrast `high − low`. It is flagged
  `is_imposed_contrast` and excluded from testing.

**Reported per cell:**
* the arm means;
* mean, SD, SE and Student-t 95% CI of `D`;
* an episode bootstrap 95% CI;
* the two-sided paired t p-value and the BH q-value;
* `n`;
* the low and high levels and the units;
* `per_unit_effect = mean / (high − low)`;
* `standardized_effect = mean / SD(Y)`, where SD(Y) is the target's SD in that scenario's observed
  calibration data.

## 5. Inference

* **Unit:** the episode. One paired difference per episode. Timesteps are never resampled
  independently.
* **Primary estimator:** paired ATE, `mean(D_i)`. The SE is `sd(D)/√n`, and the CI is a Student-t
  interval with n − 1 degrees of freedom. If every `D_i` is identical, the t-test is undefined. The
  interval then collapses to that value, and p = 1 if the value is 0, otherwise p = 0.
* **Bootstrap:**
  * 1,000 replicates by default (`--bootstrap-replicates`), percentile intervals;
  * a matrix of episode indices is drawn with replacement and applied to both arms, so pairing is
    preserved;
  * the seed is derived from `(bootstrap_seed, scenario)`, so results are deterministic;
  * reproducibility is checked on every run: a second pass with the same seed must give identical
    intervals.
* **Relative risk reduction:** `ARR / baseline_mean_risk`, reported only when the baseline mean is
  positive. Its bootstrap CI is a ratio of means and is omitted if any replicate's denominator is ≤ 0.
* **Interval coverage check** (evaluation layer): the pulse study is rerun with 400 episodes per
  scenario and an independent seed. Its means are taken as high-precision references, and we count
  how often the 50-episode intervals contain them. The reference is itself an estimate, so calibrated
  intervals are expected to cover it in about 93.5% of cells, not 95% (`1.96/√(1 + 1/8)`).
  * Cells that are exactly zero in both runs are excluded, since they cover trivially.
  * Containment uses a 1e-9 relative tolerance. Deterministic responses (identical in every episode)
    give point intervals that differ between runs only by floating-point rounding.
  * Coverage is reported overall and split by scenario, by horizon, by whether the response is
    deterministic, and by tail behaviour (below).
* **Interval-reliability flag.** Every matrix row carries `episode_effect_excess_kurtosis`,
  `fraction_zero_episodes` and `interval_reliability`. The flag is `reduced` when the per-episode
  differences are zero-inflated (some episodes exactly 0, others not) or have excess kurtosis above 5.
  It is `standard` otherwise. The t and percentile-bootstrap intervals both assume the mean of 50
  episodes is close to normal, and this flag marks the rows where that assumption is weakest. The
  coverage results are in `causal_effect_results.md`: about 0.94 where the tails are standard, about
  0.80 where they are not.

> **What the intervals mean.** They quantify Monte Carlo variation across simulated episodes and
> stochastic operating contexts. They do not quantify uncertainty about the structural equations,
> parameters, omitted variables or real-world misspecification, and they are not epistemic
> uncertainty.

## 6. Response status and thresholds

Each latent cell gets one status:

| Status | Rule |
|---|---|
| `EXACT_ZERO` | `|D_i| ≤ 1e−12` in every paired episode |
| `DETECTED` | BH q < 0.05 **and** \|standardized effect\| ≥ 0.02 |
| `NEGLIGIBLE` | the standardized 95% CI lies inside (−0.02, +0.02) |
| `INCONCLUSIVE` | anything else: not significant, and the CI still admits a material effect |
| `IMPOSED` | the source's own value at h = 0 |

**The q-values.** BH is applied over all tested cells of a view: 7,140 per view in the default run.

**The 0.02 materiality threshold.** It means 2% of the target's natural within-scenario SD. It was
fixed before the full run and is not tuned on the ground truth. Its purpose is to keep significant but
negligible responses from counting as influence, because with exact pairing even tiny effects become
significant. `--materiality` changes it.

**What "not detected" means.** It is reported as *not detected under this experiment*: pulse size,
episodes, horizons and threshold. It is never presented as proof of zero effect.

## 7. Candidate audit (Phase 2 → Phase 3)

**Inputs.** Saved Phase 2 outputs only. Nothing is rerun:
* the pooled PCMCI+ edge list (`discovered_edges.csv`);
* the 20-resample stability table (`edge_stability.csv`), discovery columns only.

**Per-scenario graphs.** The Phase 2 benchmark scored its per-scenario cells but did not save their
edge lists.
* `scripts/regenerate_scenario_graphs.py` recreates them. It reruns only those five cells, with the
  original configuration, seed, α and episodes, and saves them to
  `docs/discovery_artifacts/benchmark_seed42_e50/scenario_graphs/`. The full benchmark is not rerun.
* Each regenerated graph is checked against the stored Phase 2 metrics: SHD, TP/FP/FN at lag 0 and
  lag 1, orientation counts.
* The audit uses a graph only if it reproduces those metrics exactly. All five do, as recorded in
  `reproduction_check.json`. The rerun took about 7 minutes with 5 workers.
* If the directory is absent, `scenario_vote_count` stays empty and
  `scenario_votes_available = false`.

**Candidates.** The union of the pooled edges, every edge seen in any resample (stable, unstable or
rare), and every edge found in any per-scenario graph. Unstable, rare and per-scenario-only edges are
kept; the last group gets priority `low (per-scenario only)`. Each candidate carries:
* `pooled_discovery`, `edge_type`, `original_orientation` (mark) and `original_lag`;
* `stability_frequency` with forward / backward / unoriented / conflicting frequencies;
* `scenario_vote_count`;
* `provenance`;
* a priority: high = stable, medium = unstable or pooled, low = rare.

**Tests.**
* A lag-1 candidate X → Y is tested as `do(X)` at t and Y at **h = 1**.
* A contemporaneous candidate is tested at **h = 0** in **both** orientations. Each test is labelled
  `as_discovered`, `reverse_of_discovered`, or `unresolved` (for `o-o` / `x-x` marks and edges that
  appear only in resamples).

**Classification** (latent view, per scenario, then aggregated):

1. `INTERVENTIONAL_INFLUENCE_SUPPORTED`: `DETECTED` in every scenario, with one sign.
2. `SCENARIO_DEPENDENT`: `DETECTED` in some scenarios only, or with opposite signs.
3. `TEMPORALLY_MISALIGNED`: never `DETECTED` at the tested horizon, but `DETECTED` at another
   horizon of the profile.
4. `NO_INFLUENCE_DETECTED`: `EXACT_ZERO` or `NEGLIGIBLE` in every scenario at the tested horizon.
5. `INCONCLUSIVE`: everything else.

`total_influence_supported` is true for classes 1–2. This is the estimation layer's whole claim:
*a total response was seen*.

`per_scenario_edge_votes.csv` sets the following side by side, as a *prioritisation* summary:
* scenario discovery votes, when available;
* pooled stability;
* the number of scenarios with interventional support.

Consensus is not treated as causal proof.

## 8. Offline validation against the ground truth (evaluation only)

`causaltwin.evaluation.intervention_validation` runs after estimation. It builds the time-unrolled
reference graph from the Phase 1 ground truth, including `failure_risk`, then checks:

* **Reference relation of each audit test:**
  * `TRUE_DIRECT_EDGE`: the edge exists at the tested lag;
  * `INDIRECT_PATH_ONLY`: no direct edge, but `source[t] ⇝ target[t+h]` is reachable;
  * `NO_DIRECTED_PATH`.
* **The evaluation-only fields:**
  * `direct_edge_confirmed_by_reference` = supported ∧ direct edge;
  * `indirect_path_confirmed_by_reference` = supported ∧ ¬direct ∧ path.

  They live in `candidate_edge_audit_reference_validation.csv`, never in the estimation output.
* **Tensor reachability.** Every cell of the response tensor is compared with reachability.
  Unreachable targets must be exactly unchanged.
* **Interval coverage** against the independent high-precision run (§5).

These labels are for offline synthetic validation and are never fed back into discovery or estimation.

## 9. Sustained action study

**Design.**
* Seven templates (`causaltwin/estimation/action_catalog.py`), each `do(variable = value)` from step
  360 to the end of the episode.
* 30 episodes per scenario, seed 3030. The same episodes are used for every action, and each action is
  compared with its own paired baseline from Phase 1's `simulate_intervention`.
* **Outcome:** per-episode mean `failure_risk` over [360, 720).
* **Effect:** `ARR = mean(risk_baseline − risk_action)`. Positive means the action lowers risk in the
  model.

**The templates:**

| Action | `do()` | Semantics |
|---|---|---|
| CLEAN_EXCHANGER | blockage_index = 0.03 | fouling equation replaced: blockage held at 3% (idealised instant, permanent clean) |
| REPLACE_PUMP | pump_efficiency = 0.95 | pump degradation replaced by a constant |
| REPLACE_BEARING | bearing_wear = 0.05 | wear progression replaced by a constant |
| REDUCE_LOAD_065 / _050 | operating_load = 0.65 / 0.50 | load tracking replaced; production loss not modelled |
| COOLANT_COMMAND_090 / _100 | coolant_command = 0.90 / 1.00 | **overrides the automatic controller**; the command no longer reacts to temperature. This is not a setpoint change |

No costs, downtime or monetary values are attached. Cost-aware ranking belongs to Phase 4.

**Outputs.**
* `action_effects.csv`: per scenario, plus a `POOLED` row over all paired episodes, with t and
  bootstrap CIs and a direction label. The label is `REDUCES_RISK` or `INCREASES_RISK` when the t-CI
  excludes 0, otherwise `NOT_DISTINGUISHABLE_FROM_ZERO`.
* `action_effects_per_episode.csv`.
* `action_downstream_changes.csv`: the paired change of every variable's window mean, again as total
  effects.

**Heterogeneity** (`scenario_heterogeneity.csv`) is reported per action:
* the pooled ATE and every scenario's ATE;
* the across-scenario variance and range;
* the worst case (most harmful scenario, with CI);
* sign consistency;
* the number of scenarios where the action helps, harms, or is indistinguishable from zero.

A harmful scenario is always shown explicitly and is never averaged away by the pooled number.

**Sample-size sensitivity.** Three actions, each run on 50 episodes per scenario: CLEAN_EXCHANGER,
REDUCE_LOAD_065 and COOLANT_COMMAND_100. Estimates and CI widths are computed on the first 10, 20,
30 and 50 episodes. The prefixes are nested, and episodes are deterministic per index.

## 10. Correlation versus intervention

**Observational side.** Pearson, Spearman, the OLS slope and n come from the observed telemetry of
factual runs, with seed 5050 and 20 episodes per scenario. They are computed per scenario and pooled.

**Interventional side.**
* The latent pulse response at every horizon.
* A sustained two-level contrast. This is `do(X=q80)` versus `do(X=q20)` from step 360 to the end,
  with Y averaged over [360, 720) and expressed per unit of X. It uses seed 6060 and 30 episodes per
  scenario, and the pooled value is the mean over all paired episodes.

**Pairs.** Five, each tested in both directions:
* coolant_command ↔ outlet_temperature;
* vibration ↔ bearing_temperature;
* motor_current ↔ vibration;
* bearing_wear ↔ vibration;
* operating_load ↔ heat_generation.

**Interpretation column.** Produced by fixed rules: exact zero, CI includes zero, opposite sign, or
same sign. No conclusion is written in per pair.

## 11. CMIknn pilot (optional diagnostic)

**Setup.**
* PCMCI+ with Tigramite `CMIknn` against ParCorr on the identical subset: 1 episode per scenario, steps
  [300, 540), so 1,200 observed points, the cap.
* Same α = 0.005 and BH pruning as Phase 2.
* CMIknn settings: `knn=0.1`, `shuffle_neighbors=5`, `sig_samples=100`, `transform="ranks"`,
  `workers=1`, seed 42, `sig_blocklength=10`, `null_fit="normal"`.

**Why `null_fit="normal"`.** Empirical shuffle p-values are `(count + 1)/(B + 1)`. With B = 100 the
smallest attainable p is 0.0099, which is above α = 0.005, so no link could ever be accepted. A first
run with empirical p-values found zero edges for exactly this reason. That run is kept only as an
invalid-configuration record. The pilot instead fits a normal distribution to the B shuffled
statistics and computes p from it. `build_cmiknn_test` refuses empirical p-values whenever
`1/(B + 1) > α`.

**Why the block length is set.** Tigramite 5.2.10.1 estimates the block-shuffle length with
`np.corrcoef(..., ddof=0)`, which numpy 2.5 rejects. A fixed length of 10 steps, of the order of the
thermal time constants, avoids that code path.

**Limits.** Each run executes in its own process with a 1,500 s wall-clock limit. A run that hits the
limit is recorded as `timeout` rather than retried. CMIknn is not made the primary method because it
is nonlinear.

## 12. Assumptions and limitations

* **Model-conditional.** Every effect is a property of the Phase 1 equations. Interventions are hard,
  idealised and instantaneous. There are no soft, partial or delayed interventions.
* **Pulse size.**
  * Levels are scenario-specific q20/q80, so effects are not comparable across scenarios in raw
    units. Per-unit and standardized effects help, but responses can be nonlinear in the level.
  * A one-step pulse probes local, short-run sensitivity. Sustained interventions are a different
    estimand and are reported separately.
* **Detection depends on the design.** It depends on the pulse size, n = 50, the horizons and the 0.02
  threshold. "Not detected" is not "no effect".
* **Total, not direct.** Phase 3 measures total effects. Direct-edge status comes only from the
  reference, offline.
* **Uncertainty is Monte Carlo only** (§5).
* **Exact pairing** makes non-descendant responses exactly zero. On a real plant there would be no
  shared noise, and paired contrasts would be far noisier.
