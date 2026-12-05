# Phase 4 methodology: scenario-aware intervention recommendation

Phase 4 turns the interventional evidence of Phase 3 into **decisions**. Given what the operator
knows about the plant's operating scenario, it chooses among the seven tested action templates and
the explicit option of **no intervention**, or it abstains. Every decision comes with
machine-readable evidence and a reasoning trace. Results are in
[`optimization_results.md`](optimization_results.md).

> Result is conditional on the CausalTwin synthetic structural causal model. It is not an
> engineering safety certification or a guarantee of real-world operational benefit.

The goal is the most *defensible* decision, not the most attractive one. In practice:

* The engine never recommends an action whose conservative lower bound is not positive.
* It never hides a scenario in which an action is harmful.
* It never invents a cost, probability or safety limit.
* It never calls its choice globally optimal. It searches a finite catalogue of seven actions.

## 1. Layers and what each may read

| Layer | Package | Reads |
|---|---|---|
| Decision engine | `causaltwin.optimization` | Phase 3 artifacts (validated) and its own new experiments |
| Evaluation | `causaltwin.evaluation.optimization_metrics`, `.recommendation_validation` | the saved decisions, an independent reference simulation, and the ground-truth graph |

The optimization package never imports `causaltwin.evaluation` or anything containing
`ground_truth`. A test enforces this with an AST scan of every module. Its CSV reader refuses three
evaluation-only files:

* `candidate_edge_audit_reference_validation.csv`
* `evaluation_summary.json`
* `ground_truth_dag.json`

It also refuses any table that carries a reference-graph column, such as `reference_direct_edge`
or `in_ground_truth`. A test also checks that no evaluation-only token appears in any decision
trace.

## 2. Evidence validation

`load_phase3_evidence(dir)` validates the Phase 3 package before anything is decided:

* **Files.** Every required file exists. The response matrix may be the full CSV or the committed
  `.csv.gz`.
* **Metadata.** The required keys are present. The simulator-parameter fingerprint must equal the
  current one; evidence from a different parameterisation is refused.
* **Schema and values.** Columns exist, and the key columns are finite. Risks lie in [0, 1].
* **Risk reduction.** `risk_reduction` must equal baseline risk minus intervened risk.
* **Coverage and templates.** Every scenario × action combination is present. The action
  templates, as variable and value, match the catalogue in both the table and the metadata.
* **Episode counts.** These match `episodes_per_scenario.actions` in the metadata.
* **Response matrix.** It covers every scenario.

`load_optimization_package(dir)` applies the same checks to a Phase 4 package before the API
serves it: files, fingerprint, schema, finite values, coverage, uniqueness and templates.

## 3. Objectives

Let `R_s(a)` be the window-mean failure risk (steps 360–720) in scenario `s` when action `a` is
applied from step 360, and `R_s(∅)` the risk with no intervention. The absolute risk reduction is

    ARR_s(a) = R_s(∅) − R_s(a)        (positive = the action lowers risk)

It is estimated by paired common-random-number experiments: the same episodes are run with and
without the action, so pre-onset trajectories match exactly. That makes `ARR_s(a)` a **total
effect** of a sustained hard intervention. It is not a direct-edge coefficient. No action variable
is a parent of `failure_risk` in the synthetic model; every effect is mediated, and the traces say
so.

Let `L_s(a)` be the decision lower bound of `ARR_s(a)` (§5).

| Mode | Input | Objective | Status rule |
|---|---|---|---|
| **Known scenario** | one diagnosed `s` | `max_a L_s(a)` | per-cell rules (§6) |
| **Robust** | a set `S` of plausible scenarios | `max_a min_{s∈S} L_s(a)` (maximin) | robustly beneficial = `L_s(a) > 0` in **every** `s ∈ S` and material in at least one. RECOMMENDED only if every cell is RECOMMENDED, otherwise CONDITIONAL. If not robustly beneficial, the worst cell's status applies. |
| **Weighted** | operator probabilities `p_s` with a stated source | `max_a Σ_s p_s L_s(a)` | rejected if confidently harmful or limit-violating in any `s` with `p_s > 0`; otherwise needs `Σ p_s L_s > 0` and `Σ p_s ARR_s ≥` materiality. CONDITIONAL unless a single scenario has `p > 0` and its cell is RECOMMENDED. |

Probabilities are validated:

* each is finite and non-negative;
* they sum to 1 within 1e-6;
* every named scenario exists, and the keys match the scenario list;
* a non-empty `probability_source` is required.

The engine never estimates or assumes probabilities. The run script's single weighted example
(0.6 / 0.4) is labelled "illustrative operator input".

**No intervention** is always a candidate, with `ARR = 0` and zero burden. It is selected
(`NO_ACTION_SUPPORTED`) when no action clears the rules. The engine **abstains** (`ABSTAIN`, no
selection) instead when at least one action shows a *possible* benefit or lacks sufficient
evidence, because more evidence could change the answer. Continuing without a tested action is then
the status quo, not a recommendation.

## 4. Experiments: screening, then confirmation

Phase 3's action estimates used 30 episodes and seed 3030. Phase 4 treats them as exploratory and
runs new, independent experiments:

| Stage | Seed | Episodes | Applies to |
|---|---|---|---|
| Screening | 9090 | 100 per scenario-action | all 35 combinations |
| Confirmation | 9191 | 400 per scenario-action | combinations flagged at screening |
| Bootstrap | 9292 (derived per cell and stage) | 2,000 replicates | every estimate |

The seeds differ from every Phase 3 seed (7001, 2026, 3030, 5050, 6060, 4040, 3026);
`ExperimentConfig` rejects reuse. Episodes are simulated in chunks of 400, and chunk `k` uses
`SeedSequence([seed, k])`. All actions in a scenario share the chunk seeds, so they are compared on
the same episodes.

**Adaptive rule (pre-declared).** A combination goes to confirmation if screening raises any
reliability flag (§5), or if its conservative envelope straddles zero (trigger `SIGN_NOT_RESOLVED`).
A flagged combination is decided on the **confirmation data only**: screening and confirmation
episodes are never pooled, so the decision does not reuse the data that selected it for follow-up.
An unflagged combination is decided on its screening data. Each row of
`action_reliability_diagnostics.csv` records its evidence stage, seed, chunk seeds, screening
summary and confirmation triggers.

## 5. Episode-level uncertainty and reliability

For each vector of paired differences `d_i = risk_base,i − risk_action,i`, the engine computes:

* n, mean, SD and SE;
* skewness, excess kurtosis, zero fraction, median and MAD;
* a paired t interval and a percentile episode-bootstrap interval, both at 95%.

The **conservative envelope** is `[min(t_low, boot_low), max(t_high, boot_high)]`. It is
deliberately wider than either interval. It is **not** a guaranteed 95% procedure: both intervals
reflect Monte Carlo variation only, and neither is exact for heavy-tailed differences.

**Reliability flags** (thresholds in `ReliabilityThresholds`):

| Flag | Rule | Why |
|---|---|---|
| `SMALL_SAMPLE` | n < 30 | t interval unreliable |
| `HEAVY_TAILED_DIFFERENCES` | excess kurtosis > 5 | same threshold as Phase 3; bootstrap and t can under-cover |
| `STRONGLY_SKEWED_DIFFERENCES` | \|skew\| > 2 | t interval asymmetric error |
| `ZERO_INFLATED_DIFFERENCES` | 0.05 ≤ zero fraction < 1 | mixture of "no effect" and "effect" episodes |
| `T_BOOTSTRAP_DISAGREEMENT` | max endpoint difference > 0.5 SE | the two methods disagree materially |
| `WIDE_INTERVAL` | envelope width > 0.10 | too imprecise to rank |
| `DOCUMENTED_SCENARIO_UNDERCOVERAGE` | Phase 3 coverage of nominal 95% intervals < 0.90 | coverage measured in Phase 3: NORMAL 0.946, BLOCKAGE **0.696**, PUMP 0.961, BEARING **0.886**, OVERLOAD **0.884** |

The 0.90 cut-off is about three binomial standard errors below the 0.935 coverage expected with
Phase 3's 542 cells, so it flags scenarios whose under-coverage is unlikely to be chance.

**Reliability classes:**

| Class | Meaning |
|---|---|
| `HIGHER_RELIABILITY` | no flag |
| `REDUCED_RELIABILITY` | at least one flag on the final evidence |
| `INSUFFICIENT_SAMPLE` | n < 30 |
| `CONFIRMATION_REQUIRED` | flagged, but confirmation was disabled (`--no-confirmation`) |

**Decision bounds.**

* HIGHER reliability: the decision bounds are the envelope.
* REDUCED reliability: the distance from the mean to each envelope bound is multiplied by
  **2.0**. Phase 3's worst coverage, 0.70, corresponds to an effective z of 1.04 instead of 1.96;
  1.96 / 1.04 ≈ 1.9, rounded up to 2.0. This is a heuristic widening, not a calibrated interval.

COOLING_BLOCKAGE has the lowest documented coverage. Its estimates always carry the
undercoverage flag, and the traces show it next to the estimate.

## 6. Per-scenario status rules (applied in this order)

| Status | Rule |
|---|---|
| `REJECTED_CONSTRAINT` | violates an operator-defined hard limit (§8) |
| `INSUFFICIENT_EVIDENCE` | reliability INSUFFICIENT_SAMPLE or CONFIRMATION_REQUIRED |
| `REJECTED_HARMFUL` | envelope **upper** bound < 0: confidently increases risk |
| `NO_BENEFIT_DETECTED` | point estimate ≤ 0 (harm not established) |
| `POSSIBLE_BENEFIT` | positive estimate, decision lower bound ≤ 0 |
| `NEGLIGIBLE_BENEFIT` | decision lower bound > 0 but estimate < materiality (0.01) |
| `CONDITIONAL_RECOMMENDATION` | decision lower bound > 0, material, reliability not HIGHER |
| `RECOMMENDED` | decision lower bound > 0, material, HIGHER reliability, all limits satisfied |

**Materiality (0.01 absolute risk reduction) is a policy choice**, not a cost estimate. It is
configurable with `--materiality` or per API request. An action is selected only if its
aggregate status is RECOMMENDED or CONDITIONAL. Among those, the one with the highest objective
wins.

Decision categories returned:

* `RECOMMENDED` and `CONDITIONAL_RECOMMENDATION`;
* `NO_ACTION_SUPPORTED`, which selects `NO_INTERVENTION`;
* `ABSTAIN`, which selects nothing.

The per-action statuses `POSSIBLE_BENEFIT`, `REJECTED_HARMFUL` and `REJECTED_CONSTRAINT` appear in
the ranking for every action.

## 7. Model-alarm warnings (not safety limits)

The synthetic risk model has reference levels for six stressors, taken from `DEFAULT_PARAMETERS`:

| Variable | Reference |
|---|---|
| coolant pressure | above 3.0 bar |
| outlet temperature | above 48 °C |
| bearing temperature | above 80 °C |
| vibration | above 4.5 |
| motor current | above 100 A |
| effective coolant flow | below 22 L/min |

A warning is raised, without rejecting the action, in two cases:

* `NEW_EXCEEDANCE`: the action's window mean is beyond a reference that the baseline window mean
  was within.
* `WORSENED_EXCEEDANCE`: both are beyond the reference, and the action moves the variable further
  in the stress direction with a change CI that excludes 0.

The warning codes are `MODEL_PRESSURE_REFERENCE_EXCEEDED`, `MODEL_TEMPERATURE_REFERENCE_EXCEEDED`,
`MODEL_VIBRATION_REFERENCE_EXCEEDED`, `MODEL_CURRENT_REFERENCE_EXCEEDED` and
`MODEL_FLOW_REFERENCE_UNDERSHOT`. They are reference points of the synthetic risk equation. They
are not certified equipment limits, and every warning row says so.

## 8. Operator hard limits (enforced only when supplied)

A `HardLimit` has the fields `variable`, `unit`, `maximum` and/or `minimum`, `source`,
`rationale` and `statistic`. The unit must equal the variable's catalogue unit, and the source and
rationale must be non-empty. There are two statistics:

* `any_episode_peak` (default). The limit is violated if the variable's extreme over the
  evaluation window, in any simulated episode under the action, crosses it.
* `window_mean`. The limit is violated if the upper (or lower) 95% bound of the window mean
  crosses it.

A violating action is `REJECTED_CONSTRAINT`. The no-intervention baseline's own violations are
reported separately, so an operator can see when the plant is already outside a limit. **No limit
is configured by default, and no limit is invented.** `docs/examples/hard_limits_template.json`
contains only nulls.

## 9. Costs, utility and Pareto analysis (operator data only)

`CostProfile` is optional. Each entry has the fields `action_id`, `direct_cost`,
`downtime_minutes`, `production_loss_units`, `operator_defined_burden`, `cost_source`,
`assumptions` and `last_updated`. Validation requires:

* the profile's `source`;
* a unit for every field that has a value (`currency`, `production_unit`, `burden_unit`; downtime is
  always in minutes);
* finite, non-negative values, known actions and no duplicate actions;
* if weights are given, an explicit positive `risk` weight.

| Situation | Result |
|---|---|
| no profile | `cost_optimization_available = false`; rankings by risk only; the trace states that no monetary or downtime saving is claimed |
| profile without weights | Pareto analysis on fields complete for every evaluated action; no utility |
| profile with weights covering complete fields | utility ranking, plus Pareto |

The utility of action `a` over eligible actions (RECOMMENDED or CONDITIONAL) is

    U(a) = w_risk · B(a) − Σ_f w_f · c_f(a) / max_a' c_f(a')

Here `B(a)` is the mode's objective (the conservative benefit), and each burden is normalised by its
largest value among eligible actions. NO_INTERVENTION has `U = 0`. Every term, raw value and
divisor is returned. The final choice is the highest utility, so NO_INTERVENTION wins if no action
beats zero. The risk-only choice is always reported alongside.

The Pareto front maximises the conservative benefit and minimises each complete burden field,
over feasible actions plus NO_INTERVENTION. `docs/examples/cost_profile_template.json` contains
only nulls. **CausalTwin ships no cost data.**

## 10. Decision trace and API

Each decision returns:

* the decision and the selected action;
* the mode, scenario(s), probabilities and their source;
* the objective;
* the point estimate, envelope, decision bound, n and reliability of the worst-case cell;
* the evidence for each scenario, with seed and stage;
* supplementary evidence: Phase 3 pulse effects on `failure_risk`, detected downstream variables,
  and Phase 2 candidates with their votes, with `direct_edge_to_failure_risk_claimed: false`;
* the ranked alternatives and why each lost;
* the no-intervention baseline;
* model warnings, the hard-limit status, and the cost, utility and Pareto status;
* the policy;
* `direct_edge_claimed: false`, the search-scope statement and the validity statement;
* an ordered `reasoning_trace` that ends with the validity statement.

The API answers from a saved package; no simulation runs inside a request:

* `POST /api/v1/optimizer/recommend` takes a request in known, robust or weighted mode, with
  optional hard limits, cost profile, excluded actions and policy overrides.
* `GET /api/v1/optimizer/actions` returns the catalogue and whether a package is loaded.

The package directory comes from `CAUSALTWIN_OPTIMIZATION_PACKAGE_DIR`, and defaults to the
committed `docs/optimization_artifacts`. Error responses:

* invalid input returns **422** with the reason;
* a missing or invalid package returns **503** `optimizer_unavailable`.

## 11. Offline validation (evaluation only)

`scripts/validate_optimizer.py` re-runs all 35 combinations with **1,000 episodes and seed 9393**,
a seed the engine never sees. It then reports:

* **Interval coverage** of the t, bootstrap, envelope and decision bounds against the reference
  means. The reference is itself an estimate, so calibrated 95% intervals are expected to cover it
  with probability `2Φ(1.96/√(1+n/N)) − 1`, about 0.90 here.
* **Decision scores**: whether the selected action is beneficial under the reference in every
  listed scenario, and the regret against the best action under the reference means. The value is
  the worst case for robust mode and the weighted mean for weighted mode.
* **Harmful rejections**: whether the reference confirms the negative sign.
* **Causal pathways** (ground-truth graph): whether each action variable is a direct parent of
  `failure_risk`, and whether it has a directed path to it.

None of this is fed back to the engine.

## 12. Assumptions and limitations

* **Synthetic model.** Every number is a property of the synthetic SCM.
* **Finite catalogue.** The catalogue holds seven idealised hard interventions, applied from step
  360 to the episode end. The engine finds the best tested action, not a global optimum.
  Cleaning and replacement are instantaneous and cost-free in the model. A forced coolant command
  overrides the controller, which is not the same as a setpoint change.
* **Monte Carlo only.** The intervals reflect Monte Carlo variation only, not model
  misspecification. The 2.0 inflation is a heuristic. The envelope is not a guaranteed 95%
  procedure.
* **Maximin is conservative by design.** A scenario where every action is almost irrelevant
  (NORMAL_OPERATION) can decide a robust choice. The trace says when the worst-case benefit is below
  materiality.
* **Scenarios are given, not inferred.** Scenario diagnosis and probabilities come from the
  operator; the engine does not infer them.
* **No defaults.** There are no default costs, limits or probabilities. Analyses that need them stay
  unavailable until an operator supplies them.
