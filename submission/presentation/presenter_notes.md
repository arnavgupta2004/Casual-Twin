# CausalTwin — SNH'26 presentation: presenter notes

Twelve slides, about 7 min 10 s of speaking time, inside the 6–8 minute target. The slides carry one idea each. The technical depth that was moved off them is here, under *Technical detail*, and the same text is stored as speaker notes on each slide of `CausalTwin_SNH26_Presentation.pptx`.

Speak every risk number as a probability difference ("zero point four two two"), never as a percentage.

## Slide 1: 01 Basic Information — CausalTwin

**Takeaway.** An AI-track project for SNH-AI-01 that moves from predicting failure to choosing interventions.

**Say.** I'm Arnav Gupta, presenting CausalTwin in the AI track for problem statement SNH-AI-01. Two numbers sum it up. In a cooling blockage, cleaning the heat exchanger lowers modelled failure risk by 0.422. Forcing the coolant to 100 percent, the obvious fix, raises it by 0.214. CausalTwin is built to tell those two apart before anyone acts.

**Technical detail.**

Both numbers are absolute risk reductions (ARR): differences in the model's failure probability between the intervention and no intervention, averaged over 400 paired confirmation episodes (seed 9191). +0.422 is 0.4216 rounded; −0.214 is −0.2137. They are probability differences, not percentages, and they describe the synthetic structural causal model, not a real machine.

The ID shown is SNH-6LB9DYSW. It is the registration ID on the official SNH confirmation (issued 13 Oct 2026). That confirmation lists no separate Project ID, so the field is labelled "Project / Registration ID" rather than presenting it as something else.

The live console is at causal-twin.onrender.com and the code at github.com/arnavgupta2004/Casual-Twin.

**Qualifications.** Synthetic model. Not a real-equipment result.

**Duration.** 0:30  ·  **Transition.** Why does the obvious fix fail? Start with the problem.

## Slide 2: 02 Problem & Context — The obvious fix can make the system worse

**Takeaway.** Prediction can flag risk but cannot say which intervention helps; under a blockage the obvious fix raises risk.

**Say.** The official statement asks for more than prediction: which variables are responsible, and which interventions actually mitigate failure. Here is the case in our model. The exchanger is blocked, the outlet runs hot, so you force the coolant to 100 percent. The temperature falls. But pressure climbs above the model's 3-bar reference, and failure risk rises from 0.433 to 0.647. The symptom improves while the system gets worse.

**Technical detail.**

Numbers are window means over the post-onset window, from 400 paired episodes, do(coolant_command = 1.0) against no intervention (docs/optimization_artifacts/action_variable_effects.csv). Outlet temperature 55.35 → 51.17 °C. Coolant pressure 2.907 → 4.279 bar. Modelled failure risk 0.4332 → 0.6470, an ARR of −0.2137.

Mechanism in the model: the blockage restricts flow through the exchanger. Forcing the command drives the pump harder against that restriction. Pressure rises past the 3.0 bar reference that the synthetic risk model penalises, and that outweighs the cooling benefit.

The optimizer therefore marks COOLANT_COMMAND_100 as REJECTED_HARMFUL under cooling blockage. COOLANT_COMMAND_090 is rejected too (ARR −0.0656). The independent 1,000-episode reference confirms both (−0.2172 for the 100% case).

**Qualifications.** The 3.0 bar line is a reference inside the synthetic risk model, not a certified safety limit. Window means, not single episodes.

**Duration.** 0:40  ·  **Transition.** Who needs this answer?

## Slide 3: 02 Problem & Context — Built for the people who choose the intervention

**Takeaway.** Five groups need intervention-level, auditable evidence. The three asks of SNH-AI-01 map directly onto the system.

**Say.** The users are the people who have to pick an action: reliability engineers, predictive-maintenance engineers, operations, planners and industrial AI teams. Each has a different question, but all of them need to know what an action will change. SNH-AI-01 asks the system to discover, evaluate and recommend, and CausalTwin does those three with discovery, paired experiments and scenario-aware decisions.

**Technical detail.**

The stakeholder needs in full:
- Reliability engineers: which variables drive the failure mechanism, and how confident is that?
- Predictive-maintenance engineers: moving from an anomaly score to the effect of a specific action.
- Operations: whether an action is safe in the condition the plant is in now.
- Planners: comparing corrective actions before committing crews and parts.
- Industrial AI and monitoring teams: evidence that is auditable, uncertainty-aware and reproducible.

How the three asks map onto the system:
- Discover: PCMCI+ on observed telemetry, scored against the model's known graph.
- Evaluate: paired do() experiments with shared exogenous noise and episode-bootstrap intervals.
- Recommend: scenario-aware ranking on conservative decision lower bounds, with harmful actions rejected.

**Qualifications.** These are intended users. No user study or deployment with these groups is claimed.

**Duration.** 0:25  ·  **Transition.** Here is how the system is built.

## Slide 4: 03 Solution Overview — Five phases, one causal pipeline

**Takeaway.** Five connected phases, from a known structural model to an inspectable decision console.

**Say.** Five phases. First, a structural causal twin of a cooling loop: 16 variables, five scenarios, explicit equations and a feedback controller. Second, causal discovery from observed telemetry only, which gives hypotheses. Third, the core: paired interventions that measure what actions really do. Fourth, an optimizer that turns that evidence into scenario-aware decisions. Fifth, a console that shows the evidence. The heavy experiments run offline, and the live API serves decisions from the saved evidence.

**Technical detail.**

Phase 1, SCM: 16 variables, 5 scenario contexts (normal operation, cooling blockage, pump degradation, bearing wear, overload). It has nonlinear structural equations, lag-1 dynamics, a feedback controller (outlet_temperature[t−1] → coolant_command) and a do() operator that replaces one equation while keeping the exogenous noise. The ground-truth graph is generated from the code and used only for evaluation.

Phase 2, discovery: input is observed telemetry for 14 variables. Method: PCMCI+ with ParCorr (pc_alpha 0.005, BH-FDR), a GPDC nonlinear diagnostic, and PC and GES baselines from causal-learn. Output: a candidate graph, scored offline against the ground truth.

Phase 3, interventional evidence: paired do() pulses and action experiments with shared exogenous noise (common random numbers). Pre-onset trajectories are identical (maximum difference 0.0). Output: total effects with episode-bootstrap intervals, an audit of the Phase 2 edges, and a correlation-versus-intervention comparison.

Phase 4, optimization: seven action templates plus no intervention. Screening uses 100 episodes per cell (seed 9090); flagged cells are re-run on 400 new episodes (seed 9191). Decisions use envelopes and reliability rules, in known, robust (maximin) or weighted mode.

Phase 5, console: FastAPI with 5 endpoints, plus a React 19 / TypeScript console with 5 screens: overview, decision console, policy sandbox, telemetry, methodology.

Runtime split: phases 2–4 run as Python CLI scripts that write versioned artifacts to the repository. On Render, the API simulates telemetry live and answers /optimizer/recommend from the saved Phase 4 package. The browser shows only API responses: no mock data, no client-side effect estimates.

**Qualifications.** The ground truth is never used by discovery or decisions, only for scoring.

**Duration.** 0:45  ·  **Transition.** What was actually built, and how do we know it works?

## Slide 5: 03 Solution Overview — What was built, and how it is verified

**Takeaway.** A concrete, tested implementation: a scientific engine, an API and a deployed console.

**Say.** Everything here exists in the repository. The stack is plain Python for the science, Tigramite and causal-learn for discovery, FastAPI for the engine, and React for the console, deployed on Render. The numbers on the right show the scale: 180,000 time points for discovery, 7,280 intervention-response cells, 33 of 35 optimizer cells confirmed on new episodes, 355 automated tests, and 8 of 8 checks against the live deployment.

**Technical detail.**

Technology, all present in backend/requirements*.txt, frontend/package.json and render.yaml:
- Simulation and statistics: Python 3.12, NumPy, pandas, SciPy.
- Causal discovery: Tigramite 5.2.10.1 (PCMCI+, ParCorr, GPDC; GPL-3.0), causal-learn 0.1.4.8 (PC, GES), scikit-learn, dcor.
- Backend: FastAPI, Pydantic, pydantic-settings, Uvicorn; pytest and httpx for tests.
- Frontend: React 19, TypeScript, Vite, Tailwind CSS 4, Recharts, Vitest; deployed on Render.

Metrics:
- Discovery benchmark: 250 episodes (50 per scenario), 180,000 time points.
- Response matrix: 14 sources × 15 responses × 7 horizons × 5 scenarios = 7,280 cells per view.
- Optimizer: 35 scenario × action cells screened; 33 flagged and re-run on 400 new episodes.
- Tests: 302 backend (pytest) and 53 frontend (Vitest).
- Live deployment smoke test: 8 of 8 checks.

**Qualifications.** Test counts are software-engineering evidence, not model accuracy.

**Duration.** 0:30  ·  **Transition.** Now the AI approach, and the result that motivates it.

## Slide 6: 04 AI Approach — Correlation does not tell us what an intervention will do

**Takeaway.** Observation and intervention give opposite signs for the same pair of variables. That is why CausalTwin intervenes.

**Say.** This is algorithmic causal AI, not generative AI, and this slide is why. The coolant command and the outlet temperature have a correlation of plus 0.98: in the data, more coolant goes with hotter. That is the feedback loop. The controller raises the command because the temperature has already risen. When we intervene and force the command, each unit lowers the temperature by about 22 degrees. Same pair, opposite sign. So the pipeline runs from model, to discovery, to intervention, to uncertainty, to optimization.

**Technical detail.**

Association: Spearman ρ = +0.98 (+0.982) on pooled observational telemetry, 20 episodes per scenario.

Intervention: the sustained do() contrast per unit of the command, over 30 paired episodes, is −22.4 °C, 95% CI [−23.1, −21.6] (docs/causal_effect_results.md §7).

Reverse direction: outlet_temperature → coolant_command is +0.035 per unit [0.033, 0.036]. That is the controller's response.

Other pairs in the same table: vibration ↔ bearing_temperature (ρ +0.71) has an exactly zero interventional effect in both directions, because both are driven by a common cause (bearing wear, load). bearing_wear → vibration has a positive effect (+3.11), but the reverse direction is exactly zero.

The five stages:
1. Structural model: explicit equations.
2. Discovery: conditional-independence tests (PCMCI+ with ParCorr).
3. Intervention: replace an equation, keep the noise, compare outcomes.
4. Uncertainty: episode bootstrap, resampling whole episodes.
5. Optimization: rank actions on conservative bounds and reject harm.

There is no LLM, RAG, agent, NLP, speech or vision component, and no neural-network training.

**Qualifications.** Synthetic model. The −22.4 °C is a total effect in the model, not a plant coefficient.

**Duration.** 0:45  ·  **Transition.** The six components behind this, and how each was measured.

## Slide 7: 04 AI Components — Six AI components, each with a measured result

**Takeaway.** Every component has a quantitative result, including where it falls short.

**Say.** Six components, each with a number. Discovery is presented honestly as hypotheses: at lag zero it finds most true links, but with many false positives. That is why every candidate edge is tested by intervention: 43 of 131 tests show real influence, and the audit records that support is not proof of a direct edge. The engine screens, then confirms on independent episodes. In an independent reference, all 16 selected actions are beneficial, with a maximum regret of 0.0007.

**Technical detail.**

1. SCM: 16 variables, 5 scenarios. Baseline and intervention arms are bit-identical before onset. The ground truth is used only to evaluate.

2. Discovery (PCMCI+, primary run):
- Lag 0: 19 true adjacencies, 31 predicted; TP 17, FP 14, FN 2. Precision 0.55, recall 0.89, F1 0.68.
- Lag 1: TP 10, FP 42, FN 1. Precision 0.19, recall 0.91.
- SHD 71. Orientation: 5 correct, 3 reversed, 1 unoriented, 8 conflicting (coverage 0.47, accuracy 0.63).
- The pooled run misses the controller's lag-1 link; it is found in 4 of 5 per-scenario runs.

3. Interventional response: 7,280 cells per view, with 1,000 bootstrap replicates. Pulse study: 50 paired episodes per scenario. Action study: 30 paired. Coverage reference: 400 episodes. Full run 37.3 s.

4. Edge audit: 96 candidate edges from Phase 2, giving 131 tests (lag-0 candidates are tested in both directions). Outcomes: 43 INTERVENTIONAL_INFLUENCE_SUPPORTED, 6 scenario-dependent, 11 temporally misaligned, 71 no influence. 22 of the 49 supported or scenario-dependent tests run through indirect paths only.

5. Reliability-aware engine: screening on 100 episodes per cell (seed 9090). Flagged cells, 33 of 35, are re-run on 400 new episodes (seed 9191), never pooled with screening. Phase 3 measured interval coverage below 0.90 in cooling blockage (0.696), bearing wear (0.886) and overload (0.884). Reliability is therefore marked reduced for every material effect, bounds are widened 2×, and recommendations are CONDITIONAL.

6. Optimizer, checked against an independent 1,000-episode reference (seed 9393) that never feeds back into decisions: 16 of 16 selected actions are beneficial, maximum regret is 0.0007, and all 4 harmful rejections are confirmed.

**Qualifications.** Interventional support is not proof of a direct edge. Confirmation uses independent episodes. All validation is against the synthetic model.

**Duration.** 0:45  ·  **Transition.** What this means for the decision itself.

## Slide 8: 05 Impact — Same symptom, opposite outcomes

**Takeaway.** Under the same symptom, one action clearly helps and another clearly harms. CausalTwin separates them.

**Say.** Here are all seven tested actions under a cooling blockage. Cleaning the exchanger: plus 0.422, with a conservative lower bound of 0.385, so it is recommended, conditionally. Forcing the coolant: minus 0.214, rejected as harmful rather than averaged away. The value is moving from predicting faults to evaluating interventions. These are model results, so we claim no savings.

**Technical detail.**

ARR for all seven actions under cooling blockage, from 400 paired confirmation episodes each (action_effects_confirmatory.csv):
- CLEAN_EXCHANGER +0.4216, decision lower bound +0.3851, envelope [+0.4033, +0.4403]
- REDUCE_LOAD_050 +0.0687
- REDUCE_LOAD_065 +0.0020
- REPLACE_BEARING +0.0013
- REPLACE_PUMP +0.000053
- COOLANT_COMMAND_090 −0.0656 (rejected, harmful)
- COOLANT_COMMAND_100 −0.2137 (rejected, harmful)

The status is CONDITIONAL_RECOMMENDATION rather than unconditional because reliability is reduced in this scenario (Phase 3 coverage 0.696).

The other known scenarios:
- Pump degradation: REPLACE_PUMP, 0.031 (LB 0.023).
- Bearing wear: REPLACE_BEARING, 0.277 (LB 0.241).
- Overload: REDUCE_LOAD_065, 0.399 (LB 0.357).
- Normal operation: NO_ACTION_SUPPORTED.

Robust mode (blockage + pump degradation): CLEAN_EXCHANGER, worst-case LB +0.0025, reached in pump degradation.
Weighted 0.6 / 0.4: CLEAN_EXCHANGER, expected LB 0.232, expected ARR 0.255.

Expected value, as a capability: evaluate interventions rather than only predict faults; compare alternatives and reject condition-specific harm; make uncertainty and evidence visible.

**Qualifications.** ARR is a probability difference, not a percentage. The decision lower bound is a conservative ranking objective, not a certified guarantee. No plant costs or field outcomes were measured, so no savings are claimed.

**Duration.** 0:40  ·  **Transition.** What makes this different, and what it does not claim.

## Slide 9: 05 Differentiators and honest limits

**Takeaway.** Four implemented differentiators, four groups of limits, and future work kept separate.

**Say.** Four things set CausalTwin apart: a structural model with a known truth, evidence from interventions rather than correlation, optimization that respects uncertainty and rejects harm, and an auditable trace for every decision. The limits matter just as much. The model is synthetic, scenario probabilities come from the operator, only seven actions are tested, and the uncertainty is only partly captured. Validating on real telemetry is future work, not something we claim today.

**Technical detail.**

Differentiators in full: an explicit SCM with known ground truth; discovery from multivariate telemetry, scored honestly; correlation separated from interventional effect; paired common-random-number experiments; independent screening and confirmation seeds; reliability-aware conditional recommendations; robust (maximin) and probability-weighted modes; harmful actions rejected rather than averaged away; a reasoning trace for every decision; a live public deployment.

All nine limits, grouped on the slide:
1. The SCM is synthetic.
2. There is no real compressor field validation.
3. No real costs or certified safety limits are supplied.
4. Scenario diagnosis is not automated.
5. Scenario probabilities are operator-supplied.
6. There are seven action templates; the action space is not exhaustive, and the selection is not globally optimal.
7. Intervals reflect episode variability, not all model uncertainty.
8. The 2× reliability widening is a heuristic.
9. Discovery has false positives and unresolved orientation.

Not implemented (future work): validation on real telemetry with event logs; automated scenario diagnosis; cost-aware action selection; domain review of the action set and limits.

**Qualifications.** Future work is not implemented functionality.

**Duration.** 0:40  ·  **Transition.** Let me show it in the live console.

## Slide 10: 05 Demo — Four steps in the live console

**Takeaway.** The key numbers can be checked in the real deployed product in under two minutes.

**Say.** In the live console, select cooling blockage and run the recommendation. Clean exchanger is selected: 0.4216, lower bound 0.3851, on 400 confirmation episodes. In the ranked alternatives, both forced-coolant actions are rejected as harmful in cooling blockage. Then open the evidence: the reasoning trace, the warnings and the uncertainty bounds.

**Technical detail.**

Full click path: open https://causal-twin.onrender.com → Decision Console → Known scenario → Cooling blockage → Run recommendation.

The summary shows:
- CONDITIONAL RECOMMENDATION, reliability Reduced.
- Estimated ARR +0.4216, decision lower bound +0.3851, conservative envelope [+0.4033, +0.4403].
- n = 400, evidence stage confirmation, seed 9191.
- Cost optimization: not available (no cost profile supplied).

The ranked alternatives table (the screenshot on this slide) shows COOLANT_COMMAND_090 and COOLANT_COMMAND_100 as "Rejected · harmful", with harm evidence "harmful in Cooling blockage".

Then switch to Robust (blockage + pump degradation) or Probability-weighted (0.6 / 0.4, operator-supplied) mode. Open the reasoning trace and the warnings panel, which shows 4.279 bar > 3 bar model reference.

The screenshot was captured from the live deployment with headless Chrome and only cropped.

**Qualifications.** The free Render backend may take about a minute to wake after inactivity.

**Duration.** 0:40  ·  **Transition.** Finally, the AI-track checklist.

## Slide 11: AI Track Checklist 1/2 — Models, provider, data and training

**Takeaway.** Transparent facts: what each method is, no external AI provider, synthetic data, no training.

**Say.** For the checklist. The models are a structural model, a discovery algorithm, statistical tests, estimators and a decision policy, not trained neural networks. There is no LLM or external AI provider. All data is synthetic. Nothing was fine-tuned, and the times listed are experiment runtimes, not training.

**Technical detail.**

A. Models:
- SCM with 16 equations.
- PCMCI+ with ParCorr (primary) and GPDC (nonlinear diagnostic).
- PC and GES baselines.
- Paired intervention contrasts with episode bootstrap.
- A scenario-aware optimizer (known, robust maximin, weighted).

B. Provider: none. All computation is in-repository Python.

C. Datasets, per experiment and not summed:
- Discovery: 250 episodes, 180,000 time points.
- Interventional evidence: 50 paired pulse episodes and 30 paired action episodes per scenario, plus a 400-episode coverage reference.
- Optimization: 100 screening episodes per cell (35 cells), 400 confirmation episodes (33 cells), and a 1,000-episode offline reference.

D. Fine-tuning: not applicable.

E. Training time: not applicable. Experiment runtimes on a local CPU:
- Phase 3 evidence run: 37.3 s (peak RSS 871 MB).
- Optimizer: 15.3 s (peak RSS 579 MB).
- Offline validation: 24.5 s.
- The full discovery benchmark took about 10 hours, because PCMCI+ cost grows superlinearly with sample size.

**Qualifications.** Runtimes are single local runs, not benchmarks.

**Duration.** 0:25  ·  **Transition.** And the runtime facts.

## Slide 12: AI Track Checklist 2/2 — Tokens, latency, hardware and pipeline type

**Takeaway.** Zero LLM tokens, observed request timings, CPU only, and no embeddings, RAG or agents.

**Say.** No tokens are used, because there is no LLM inference. The timings are individual requests from two smoke-test runs against the public deployment, so they are observations, not a benchmark or a guarantee. Everything runs on CPU. There are no embeddings, no vector database, no RAG and no agents. CausalTwin tests interventions, quantifies uncertainty and rejects harmful actions. Thank you.

**Technical detail.**

F. Tokens: 0. The known, robust and weighted recommendations each evaluate stored evidence cells.

G. Latency: each value is one request, measured client-side, including network time, against https://causaltwin-api-tpmw.onrender.com.
- Earlier run: health 0.91, scenarios 0.50, actions 0.54, known 0.96, robust 1.03, weighted 0.48, telemetry 2.36 s.
- Re-run on 5 Dec 2026: 3.05, 0.97, 4.42, 1.33, 0.71, 1.00, 4.96 s, and the CORS check 1.85 s.
- Both runs passed all 8 checks. The difference between runs shows the variance of the free tier, which can cold-start after inactivity (about a minute).

H. Hardware: no GPU, no VRAM. Peak API process RSS was about 157 MB, measured locally on macOS during the smoke sequence (not a Render production figure).

I. Embeddings / vector database: none.

J. RAG / agents / multimodal: none.

**Qualifications.** Two single runs are not a performance guarantee.

**Duration.** 0:25  ·  **Transition.** Close, then questions.

