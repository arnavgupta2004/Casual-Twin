# Phase 4 results: scenario-aware intervention recommendations

Methodology: [`optimization_methodology.md`](optimization_methodology.md). The committed artifacts
are in [`optimization_artifacts/`](optimization_artifacts/). The per-episode tables are gzipped and
offline validation is in `validation/`.

> Result is conditional on the CausalTwin synthetic structural causal model. It is not an
> engineering safety certification or a guarantee of real-world operational benefit.
>
> The engine selects the best of seven tested action templates plus no intervention. It does not
> search a continuous action space, so no selection is claimed to be globally optimal.

## How the results were produced

```bash
python scripts/run_optimizer.py --phase3-dir docs/causal_evidence_artifacts \
  --out-dir data/generated/optimization --screen-episodes 100 --confirmation-episodes 400 --seed 9090 \
  --weights COOLING_BLOCKAGE=0.6,PUMP_DEGRADATION=0.4 --weights-source "illustrative operator input"
python scripts/validate_optimizer.py --package-dir data/generated/optimization --reference-episodes 1000
```

Run configuration:

| Setting | Value |
|---|---|
| Seeds | screening 9090, confirmation 9191, bootstrap 9292 (2,000 replicates), validation reference 9393 |
| Runtime (optimizer) | 15.3 s, peak RSS 579 MB |
| Runtime (validation) | 24.5 s |

No cost profile and no hard limits were supplied, so the run reports neither. The 0.6 / 0.4
probabilities are an illustrative operator input; they are not an estimate.

## 1. Experiments and reliability

* **Screening.** 100 paired episodes for each of the 35 scenario × action combinations.
* **Confirmation.** 33 combinations were flagged and re-run with 400 new episodes, and decided on
  those alone.
* **Unflagged.** The two unflagged combinations were NORMAL_OPERATION × REDUCE_LOAD_050 and
  NORMAL_OPERATION × COOLANT_COMMAND_100. Both have small, clearly negative effects and stay on
  screening data with HIGHER reliability.

**No final estimate with a material effect is HIGHER reliability.** Every material effect is
REDUCED_RELIABILITY:

| Scenario | Why reliability is reduced |
|---|---|
| COOLING_BLOCKAGE, BEARING_WEAR, OVERLOAD_CONDITION | DOCUMENTED_SCENARIO_UNDERCOVERAGE (Phase 3 coverage 0.696 / 0.886 / 0.884) |
| PUMP_DEGRADATION | heavy-tailed, strongly skewed differences (excess kurtosis 6–33) |
| NORMAL_OPERATION | heavy-tailed differences, but every effect there is below 0.001 |

So the engine issues **CONDITIONAL_RECOMMENDATION**, never RECOMMENDED, and uses 2×-inflated
decision bounds. This is the intended outcome of the policy, not a failure. RECOMMENDED would
require clean diagnostics in a scenario with adequate documented coverage.

**Replication against Phase 3** (30 episodes, seed 3030):

* 33 of 35 combinations have the same sign.
* All 35 have overlapping envelopes.
* 34 of 35 final means lie inside the Phase 3 envelope.

The two sign changes are near-zero effects: COOLING_BLOCKAGE × REPLACE_PUMP (−0.0005 → +0.0001) and
OVERLOAD_CONDITION × COOLANT_COMMAND_100 (+0.0013 → −0.0014). Neither drives a decision.

![uncertainty](optimization_artifacts/plot_risk_reduction_uncertainty.png)

## 2. Known-scenario rankings

Each cell shows the decision lower bound of the absolute risk reduction and the status. The point
estimate is in parentheses. The selected action in each row is in **bold**.

| Scenario | 1st | 2nd | 3rd | Rejected as harmful | Decision |
|---|---|---|---|---|---|
| NORMAL_OPERATION | COOLANT_COMMAND_090 +0.0005 (0.0007) negligible | REDUCE_LOAD_065 +0.0001 negligible | CLEAN_EXCHANGER +0.0001 negligible | COOLANT_COMMAND_100, REDUCE_LOAD_050 | **NO_ACTION_SUPPORTED → NO_INTERVENTION** |
| COOLING_BLOCKAGE | **CLEAN_EXCHANGER +0.385 (0.422)** | REDUCE_LOAD_050 +0.060 (0.069) | REPLACE_BEARING +0.001 negligible | COOLANT_COMMAND_090 (−0.066), COOLANT_COMMAND_100 (−0.214) | CONDITIONAL |
| PUMP_DEGRADATION | **REPLACE_PUMP +0.023 (0.031)** | COOLANT_COMMAND_100 +0.019 (0.023) | COOLANT_COMMAND_090 +0.014 (0.017) | none | CONDITIONAL |
| BEARING_WEAR | **REPLACE_BEARING +0.241 (0.277)** | REDUCE_LOAD_050 +0.060 (0.071) | COOLANT_COMMAND_090 +0.029 (0.032) | none | CONDITIONAL |
| OVERLOAD_CONDITION | **REDUCE_LOAD_065 +0.357 (0.399)** | REDUCE_LOAD_050 +0.356 (0.398) | REPLACE_BEARING +0.027 (0.032) | none (COOLANT_COMMAND_100: no benefit) | CONDITIONAL |

Each scenario's root-cause repair comes first, and each has a confirmed effect. In
NORMAL_OPERATION no action reaches the 0.01 materiality threshold, so the engine selects no
intervention instead of acting on a +0.0007 effect.

In PUMP_DEGRADATION, REPLACE_PUMP beats forcing the coolant command to 100% on the decision lower
bound. The smoke run with 80 confirmation episodes ranked them the other way; the full 400-episode
confirmation resolved the order.

![rankings](optimization_artifacts/plot_scenario_rankings.png)
![heatmap](optimization_artifacts/plot_scenario_action_heatmap.png)

## 3. Robust (maximin) rankings

The objective is the minimum, over the plausible set, of the decision lower bound. An action is
robustly beneficial if its decision lower bound is positive in every listed scenario and its
benefit is material in at least one.

| Plausible set | Selected | Worst-case decision LCB (scenario) | Notes |
|---|---|---|---|
| all five | CLEAN_EXCHANGER | +0.0001 (NORMAL) | material only in BLOCKAGE; 3 actions rejected as harmful somewhere |
| NORMAL + BLOCKAGE | CLEAN_EXCHANGER | +0.0001 (NORMAL) | |
| NORMAL + PUMP | COOLANT_COMMAND_090 | +0.0005 (NORMAL) | maximin prefers it to REPLACE_PUMP (+0.0001 in NORMAL) |
| NORMAL + BEARING | COOLANT_COMMAND_090 | +0.0005 (NORMAL) | |
| NORMAL + OVERLOAD | REDUCE_LOAD_065 | +0.0001 (NORMAL) | |
| BLOCKAGE + PUMP | CLEAN_EXCHANGER | +0.0025 (PUMP) | COOLANT_COMMAND_090/100 rejected: harmful in BLOCKAGE |
| BLOCKAGE + BEARING | REDUCE_LOAD_050 | +0.060 (BEARING) | the only action material in both |
| BLOCKAGE + OVERLOAD | REDUCE_LOAD_050 | +0.060 (BLOCKAGE) | |
| PUMP + BEARING | COOLANT_COMMAND_100 | +0.019 (PUMP) | would be harmful under BLOCKAGE, which is not in this set |
| PUMP + OVERLOAD | COOLANT_COMMAND_090 | +0.0075 (OVERLOAD) | |
| BEARING + OVERLOAD | REDUCE_LOAD_050 | +0.060 (BEARING) | |

Every robust decision is CONDITIONAL. Two behaviours matter:

* **Opposite effects across scenarios are never averaged away.** Forcing coolant to 90% or 100%
  helps in pump degradation and bearing wear but is confidently harmful in cooling blockage: it
  raises coolant pressure into the model-alarm region (−0.066 and −0.214 risk reduction). Whenever
  BLOCKAGE is plausible, those actions are REJECTED_HARMFUL.
* **Maximin is decided by the weakest scenario.** With NORMAL_OPERATION in the set, the worst-case
  benefit is about 0.0001–0.0005. The trace says explicitly that the guaranteed worst-case benefit is
  small, that no listed scenario is made worse, and in which scenarios the benefit is material.
  An operator who sees this should consider whether NORMAL is really plausible, or use weighted mode
  with documented probabilities.

![robust](optimization_artifacts/plot_robust_min_benefit.png)

## 4. Probability-weighted example (illustrative operator input)

The weights are COOLING_BLOCKAGE 0.6 and PUMP_DEGRADATION 0.4, labelled as illustrative operator
input.

| Rank | Action | Status | Expected decision LCB | Expected ARR | Note |
|---|---|---|---|---|---|
| 1 | **CLEAN_EXCHANGER** | CONDITIONAL | +0.232 | +0.255 | worst scenario PUMP (+0.004, negligible there) |
| 2 | REDUCE_LOAD_050 | CONDITIONAL | +0.035 | +0.042 | only possible benefit in PUMP |
| 3 | REPLACE_PUMP | CONDITIONAL | +0.009 | +0.012 | only possible benefit in BLOCKAGE |
| 6 | COOLANT_COMMAND_090 | REJECTED_HARMFUL | −0.037 | −0.032 | harmful in BLOCKAGE (p = 0.6) |
| 7 | COOLANT_COMMAND_100 | REJECTED_HARMFUL | −0.129 | −0.119 | harmful in BLOCKAGE |

A harmful scenario with positive probability rejects an action outright; it is not offset by
benefit elsewhere.

## 5. Harmful-action rejection

Four scenario × action cells are REJECTED_HARMFUL: their conservative upper bound is below 0.

| Scenario | Action | Engine estimate | Reference mean (1,000 episodes, seed 9393) |
|---|---|---|---|
| COOLING_BLOCKAGE | COOLANT_COMMAND_100 | −0.2137 | −0.2172 |
| COOLING_BLOCKAGE | COOLANT_COMMAND_090 | −0.0656 | −0.0664 |
| NORMAL_OPERATION | REDUCE_LOAD_050 | −0.0008 | −0.0007 |
| NORMAL_OPERATION | COOLANT_COMMAND_100 | −0.0003 | −0.0002 |

The independent reference confirms the sign in **4 of 4** cases. The two NORMAL cases are real but
tiny; they are rejected because the rule is about the sign, not the magnitude.

## 6. Abstention and no-action behaviour

* In the real evidence, the only no-selection decision is **NORMAL_OPERATION →
  NO_ACTION_SUPPORTED**. Every candidate there is negligible or harmful, so no intervention is the
  supported choice.
* `ABSTAIN` was not triggered by the shipped evidence: confirmation resolved every combination that
  was flagged at screening. It is exercised by the deterministic test fixtures in
  `backend/tests/test_optimization.py`:
  - a possible benefit only (positive mean with a negative lower bound);
  - insufficient sample;
  - a robust set in which the only robust candidate is excluded.
* Through the API, `excluded_actions` or a stricter `materiality_risk_reduction` produces
  abstention or no-action decisions on the same package.

## 7. Model-alarm warnings

Five warnings were raised. They are synthetic risk-model reference points, not safety limits, and
none rejects an action.

| Scenario | Action | Code | Kind | Window mean (baseline → action) |
|---|---|---|---|---|
| COOLING_BLOCKAGE | COOLANT_COMMAND_090 | MODEL_PRESSURE_REFERENCE_EXCEEDED | NEW_EXCEEDANCE | 2.91 → 3.66 bar (reference 3.0) |
| COOLING_BLOCKAGE | COOLANT_COMMAND_100 | MODEL_PRESSURE_REFERENCE_EXCEEDED | NEW_EXCEEDANCE | 2.91 → 4.28 bar |
| COOLING_BLOCKAGE | REDUCE_LOAD_050 | MODEL_FLOW_REFERENCE_UNDERSHOT | WORSENED_EXCEEDANCE | 13.77 → 12.53 L/min (reference 22) |
| COOLING_BLOCKAGE | REPLACE_BEARING | MODEL_FLOW_REFERENCE_UNDERSHOT | WORSENED_EXCEEDANCE | 13.773 → 13.763 L/min (tiny, CI excludes 0) |
| PUMP_DEGRADATION | REDUCE_LOAD_050 | MODEL_FLOW_REFERENCE_UNDERSHOT | NEW_EXCEEDANCE | 22.68 → 19.86 L/min |

The first two are the mechanism behind the harmful coolant actions in blockage. The third is
attached to the robust selection REDUCE_LOAD_050 for BLOCKAGE + BEARING and BLOCKAGE + OVERLOAD,
and appears in those traces. At half load the coolant controller lowers its command (−0.043 on average), so
flow falls further below the reference even as outlet temperature drops by 7.2 °C.

## 8. Costs and Pareto analysis

**Unavailable in this run, by design.** No operator cost profile was supplied, so:

* `cost_optimization_available = false` in every decision;
* rankings are by risk reduction only;
* `pareto_front.csv` is empty, and no Pareto plot is drawn;
* every trace states: "No monetary savings, downtime savings or cost-optimal decisions are claimed."

The functionality itself is implemented and tested on fixtures:

* profile validation (units, sources, non-negativity, explicit risk weight);
* the utility decomposition, with every term returned;
* NO_INTERVENTION winning when burden outweighs benefit;
* Pareto dominance.

An operator can supply a profile to `--cost-profile` or in the API request.
[`examples/cost_profile_template.json`](examples/cost_profile_template.json) contains only nulls.

## 9. Selected recommendations and their evidence

All five scenario-specific recommendations act through mediators; none claims a direct edge to
`failure_risk`.

| Decision | Action, do() | ARR (decision LCB) | n, stage, seed | Reliability | Supplementary evidence |
|---|---|---|---|---|---|
| BLOCKAGE: CONDITIONAL | CLEAN_EXCHANGER, do(blockage_index = 0.03) | 0.422 (0.385) | 400, confirmation, 9191 | REDUCED (undercoverage) | Phase 3 pulse: raising blockage_index raises failure_risk at every horizon; downstream: coolant pressure, flow, command, outlet and bearing temperature |
| PUMP: CONDITIONAL | REPLACE_PUMP, do(pump_efficiency = 0.95) | 0.031 (0.023) | 400, confirmation, 9191 | REDUCED (heavy tails, skew 3.4) | pulse: raising pump_efficiency lowers failure_risk; positive skew = benefit concentrated in high-risk episodes |
| BEARING: CONDITIONAL | REPLACE_BEARING, do(bearing_wear = 0.05) | 0.277 (0.241) | 400, confirmation, 9191 | REDUCED (undercoverage) | pulse: raising bearing_wear raises failure_risk; downstream includes vibration, heat generation, motor current, bearing temperature |
| OVERLOAD: CONDITIONAL | REDUCE_LOAD_065, do(operating_load = 0.65) | 0.399 (0.357) | 400, confirmation, 9191 | REDUCED (undercoverage) | pulse: raising load raises failure_risk; via heat generation, current, vibration, temperatures. A fixed load is not a free efficiency gain |
| NORMAL: NO_ACTION_SUPPORTED | NO_INTERVENTION | 0 | — | — | every effect is below 0.001 |

The full machine-readable evidence is in
[`optimization_artifacts/recommendation_traces.json`](optimization_artifacts/recommendation_traces.json),
with one entry per request.

## 10. Offline validation (evaluation only, never fed back)

The reference experiment used 1,000 episodes per combination with seed 9393.

**Decisions.**

* 16 of 17 decisions select an action.
* **16 of 16** selected actions are beneficial under the reference in every listed scenario.
* Maximum regret against the reference oracle is **0.0007**; the mean is 0.00008.
* The largest regret is NORMAL_OPERATION, where the engine chose no intervention over a +0.0007
  effect. That regret is the cost of the materiality policy.

**Harmful rejections.** The reference confirms 4 of 4.

**Interval coverage of reference means** (expected 0.904 if the intervals are calibrated):

| Interval | Overall | COOLING_BLOCKAGE |
|---|---|---|
| t | 0.971 | 0.857 |
| bootstrap | 0.971 | 0.857 |
| envelope | 0.971 | 0.857 |
| decision bounds | **1.000** | 1.000 |

With 7 cells per scenario these are coarse, but the pattern is consistent with Phase 3's
documented under-coverage in blockage. The inflated decision bounds covered every reference mean.

**Causal pathways** (ground-truth graph): **0 of 7** action variables are direct parents of
`failure_risk`, and **7 of 7** have a directed path to it. The recommendations work through
mediated pathways, exactly as their traces state, and no direct edge is claimed.

## 11. What this does not show

* **Industrial validity.** Nothing here is validated against a real compressor. Every effect is a
  property of the synthetic model.
* **Robustness to misspecification.** Coverage is Monte Carlo coverage against the same model, not
  robustness to model error.
* **Real-world costs, downtime or limits.** None were supplied, so cost-aware and constrained
  decisions remain operator-dependent capabilities.
* **Scenario diagnosis.** Phase 4 takes the scenario, or the plausible set and probabilities, as an
  input.
