# CausalTwin — likely judge questions and accurate answers

Every number below is in the repository (`docs/` and the live console). Where an answer is "no", it says so.

## 1. Is this real industrial data?

No. All data comes from a synthetic structural causal model (SCM) of a compressor cooling loop: 16 variables, 5 scenario contexts, nonlinear equations, lag-1 dynamics and a feedback controller. That choice is deliberate. With a known ground truth, discovery can be scored and intervention effects checked, which real plant data cannot provide. It also means there is no field validation yet.

## 2. Why use a synthetic model at all?

Causal claims can only be scored against a known truth. The SCM supplies the true graph, used only for evaluation and never by discovery, and it can apply `do()` interventions exactly. Real plant telemetry has neither. The pipeline is designed so that the discovery and decision stages take telemetry and evidence tables as input. Moving to real data needs validated interventional evidence for that plant, which is the main open step.

## 3. How good is the causal discovery?

Moderate, and reported as such. PCMCI+ with ParCorr over 250 episodes (180,000 time points), pc_alpha 0.005, BH-FDR:

- **Lag 0:** 17 of 19 true adjacencies found, with 14 false positives (precision 0.55, recall 0.89, F1 0.68).
- **Lag 1:** precision 0.19, recall 0.91 (10 TP, 42 FP, 1 FN).
- **Overall:** SHD 71. Only 5 of the 17 found lag-0 adjacencies are correctly oriented; orientation coverage is 0.47 and accuracy 0.63.
- **Missed edge:** the pooled run misses the controller's lag-1 link, which appears in 4 of 5 per-scenario runs.

That is why discovery output is treated as hypotheses to test, not as the causal graph.

## 4. If discovery is that noisy, why trust the recommendations?

Recommendations do not depend on the discovered graph being right. They come from paired interventional experiments in the simulator: the same exogenous noise with and without the action. They are screened on 100 episodes and re-decided on 400 new ones with a different seed. An independent 1,000-episode reference confirms all 16 selected actions as beneficial (maximum regret 0.0007) and confirms all 4 harmful rejections. The trust is in the interventional evidence, within the model.

## 5. What exactly does "+0.422" mean?

It is an absolute risk reduction (ARR) in probability units. Under cooling blockage, cleaning the heat exchanger lowers the model's failure probability by 0.422 on average across 400 paired confirmation episodes: 0.4216, with a decision lower bound of 0.3851. It is not 42% and not a relative reduction. It describes the synthetic model, not a real machine.

## 6. Why does forcing coolant to 100% make things worse?

In the model, a blocked exchanger restricts flow. Forcing the command to 100% lowers the outlet temperature (55.4 → 51.2 °C), but it drives coolant pressure from 2.91 to 4.28 bar, above the model's 3.0 bar reference. Modelled failure risk then rises from 0.433 to 0.647 (ARR −0.2137). These are window means over 400 paired episodes. The 3.0 bar line is a reference inside the synthetic risk model, not a certified safety limit.

## 7. What is the correlation-versus-intervention result?

On pooled observational telemetry, coolant command and outlet temperature have a Spearman correlation of +0.98. The sustained interventional effect of the command on temperature is −22.4 °C per unit (95% CI [−23.1, −21.6]): the opposite sign. The controller raises the command because the temperature is already high. The reverse direction, temperature to command, is +0.035 per unit, which is the controller's response. Correlation alone gives the wrong sign for the action.

## 8. Does CausalTwin diagnose which fault is happening?

No. Scenario diagnosis is not automated. The operator chooses a known scenario, a set of plausible scenarios (robust mode), or supplies scenario probabilities (weighted mode). The probabilities are operator inputs, labelled illustrative in the demo (0.6 / 0.4). They are not inferred.

## 9. What do "robust" and "weighted" modes do?

- **Robust:** picks the action with the best worst-case decision lower bound across the chosen scenarios (maximin). For cooling blockage plus pump degradation it selects CLEAN_EXCHANGER, with a worst-case lower bound of +0.0025, reached in pump degradation.
- **Weighted:** maximises the probability-weighted lower bound. With 0.6 / 0.4 it selects CLEAN_EXCHANGER: expected lower bound 0.232, expected ARR 0.255.

In both modes, an action that is materially harmful in any included scenario is rejected rather than averaged away.

## 10. Why is every recommendation "conditional"?

Phase 3 measured the coverage of its own 95% intervals. In cooling blockage it was only 0.696; bearing wear was 0.886 and overload 0.884. The optimizer therefore marks the reliability of the material effects as reduced, widens the decision bounds by 2×, and labels the recommendation CONDITIONAL rather than unconditional. The 2× factor is a policy heuristic, not a statistical guarantee.

## 11. Is the selected action globally optimal?

No. The optimizer chooses among seven fixed action templates plus no intervention. It does not search a continuous action space, and no cost profile was supplied, so it ranks by modelled risk reduction only. "Best of the tested templates under the model" is the accurate claim.

## 12. Is there any LLM, GenAI, RAG or agent in the system?

No. There is no LLM, no external AI provider, no RAG, no embeddings or vector database, no agents, no NLP, speech or vision, and no neural-network training. LLM token usage is zero. CausalTwin is algorithmic causal AI: a structural model, constraint-based discovery (PCMCI+), interventional experiments, bootstrap uncertainty and a decision policy.

## 13. What is computed live, and what offline?

- **Offline (Python CLI scripts):** phases 2–4 run as experiments that write versioned artifacts to the repository.
- **Runtime (FastAPI on Render):** the simulator generates telemetry, and `/optimizer/recommend` evaluates the saved Phase 4 evidence package for the requested mode.
- **Browser (React):** the console only displays what the API returns. It has no mock data and computes no effects.

## 14. How fast is it, and what does it run on?

It runs on CPU only; no GPU is used. Two single smoke-test runs against the public deployment, client-side including network time:

| Run | Health | Scenarios | Actions | Known | Robust | Weighted | Telemetry |
|---|---:|---:|---:|---:|---:|---:|---:|
| Earlier run (s) | 0.91 | 0.50 | 0.54 | 0.96 | 1.03 | 0.48 | 2.36 |
| Re-run, 5 Dec 2026 (s) | 3.05 | 0.97 | 4.42 | 1.33 | 0.71 | 1.00 | 4.96 |

These are observations, not a benchmark. The free Render instance can take about a minute to wake from a cold start.

Memory: peak API RSS was about 157 MB, measured locally on macOS during the smoke sequence (not on Render). The optimizer run peaked at 579 MB locally.

## 15. How was the software tested?

- 302 backend tests (pytest) and 53 frontend tests (Vitest).
- A live smoke test of 8 checks, all passing on both runs.
- Phase 3 checks that the baseline and intervention arms are identical before onset (maximum pre-onset difference 0.0).

The test counts show engineering quality, not model accuracy.

## 16. Has it improved safety or saved money anywhere?

No. There is no deployment at a plant, no measured safety outcome and no cost data, so no savings or safety improvements are claimed. The value demonstrated is methodological: the system tells a helpful action from a harmful one under the same symptom, within a model whose truth is known.

## 17. What would it take to use this on a real compressor?

1. Validated telemetry with event logs.
2. Domain review of the action set and of the pressure and other limits.
3. A source of interventional evidence: historical maintenance actions treated as natural experiments, controlled trials, or a calibrated plant model.
4. A real cost and risk profile.
5. Validation of scenario probabilities, or an added diagnosis stage.

The discovery, evidence and decision stages would remain. Only the data and the evidence source change.

## 18. What licences do the main dependencies carry?

Tigramite (PCMCI+, ParCorr, GPDC) is GPL-3.0, so redistribution needs to respect that licence. causal-learn provides the PC and GES baselines. The runtime stack is FastAPI, Pydantic, Uvicorn, NumPy, pandas and SciPy, with React 19, TypeScript, Vite, Tailwind CSS and Recharts in the browser.
