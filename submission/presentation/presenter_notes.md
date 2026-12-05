# CausalTwin — SNH'26 presentation: presenter notes

Twelve slides, about 7 min 25 s of speaking time, inside the 6–8 minute target. If a live demo replaces slide 10, keep it to the nine listed steps. The same text is stored as speaker notes on each slide of `CausalTwin_SNH26_Presentation.pptx`.

Speak every risk number as a probability difference ("zero point four two two"), never as a percentage.

## Slide 1: 01 Basic Information — CausalTwin, Causal Intelligence Console

**Takeaway.** Who and what: an AI-track project for SNH-AI-01 that moves from predicting failure to choosing interventions.

**Say.** I'm Arnav Gupta, presenting CausalTwin in the AI track for problem statement SNH-AI-01. Two numbers sum up the project. In a cooling blockage, cleaning the heat exchanger reduces modelled failure risk by 0.422. Forcing the coolant to 100 percent, which is the obvious fix, increases it by 0.214. CausalTwin is built to tell those two apart before anyone acts.

**Technical detail (for questions).** Both values are absolute risk reductions in probability units from 400 paired confirmation episodes in the synthetic model. They are not percentages. The Project ID is still a placeholder; the SNH registration ID is SNH-6LB9DYSW.

**Duration.** 0:30  ·  **Transition.** Why does the obvious fix fail? Start with the problem.

## Slide 2: 02 Problem & Context — Prediction does not say which fix works

**Takeaway.** Predictive maintenance can flag risk, but it cannot say which intervention helps; the wrong fix can make things worse.

**Say.** The official problem statement asks for more than prediction. It asks which variables are responsible and which interventions actually mitigate failure. Here is the concrete case from our model. Under a cooling blockage, forcing the coolant command to 100 percent does cool the outlet, from 55.4 to 51.2 degrees. But the blocked exchanger pushes coolant pressure from 2.91 to 4.28 bar, above the model's 3-bar reference, and modelled failure risk rises from 0.433 to 0.647. The symptom improves while the system gets worse.

**Technical detail (for questions).** These are window means over 400 paired episodes. The 3.0 bar line is a reference in the synthetic risk model, not a certified safety limit.

**Duration.** 0:45  ·  **Transition.** Who needs this answer?

## Slide 3: 02 Problem & Context — Built for the people who choose the intervention

**Takeaway.** Five stakeholder groups need intervention-level, auditable evidence; the three asks of SNH-AI-01 map directly onto the system.

**Say.** The users are the engineers and teams who have to pick an action: reliability, predictive-maintenance, operations, planning and industrial AI teams. SNH-AI-01 asks for three things: discover potential causal relationships, evaluate intervention effects, and recommend evidence-supported actions. Those map one-to-one onto discovery with PCMCI+, paired do-interventions, and a scenario-aware recommender.

**Technical detail (for questions).** Stakeholder needs are framed as questions the console answers. No user study or deployment with these groups is claimed.

**Duration.** 0:30  ·  **Transition.** Here is how the system is built.

## Slide 4: 03 Solution Overview — Five phases from structural model to console

**Takeaway.** A five-phase pipeline with explicit inputs, methods and outputs; the heavy experiments run offline, and the API serves decisions from the saved evidence.

**Say.** Phase 1 is the structural causal digital twin: 16 variables, five scenarios, explicit equations and a do-operator. Phase 2 runs PCMCI+ on observed telemetry only. Phase 3 tests what interventions actually do, with paired experiments. Phase 4 turns that evidence into scenario-aware decisions. Phase 5 is the console. The experiments run offline and write versioned artifacts. At runtime, FastAPI simulates telemetry and runs the decision engine over the saved Phase 4 package, and the React console shows only what the API returns.

**Technical detail (for questions).** The frontend computes no effects; it renders API responses. The ground-truth graph is used only for evaluation, never by discovery.

**Duration.** 0:45  ·  **Transition.** What was actually built, and with what?

## Slide 5: 03 Solution Overview — What was built

**Takeaway.** Concrete implementation: a tested scientific engine, an API and a deployed console, on a verified stack.

**Say.** Everything on this slide exists in the repository. The simulator, a discovery benchmark on 180,000 time points, a causal-evidence pipeline with a 7,280-cell response matrix per view, an optimizer covering 35 scenario-action cells, an API and a five-screen console. It is covered by 302 backend tests and 53 frontend tests, and the public deployment passes an 8-of-8 smoke test.

**Technical detail (for questions).** Test counts show software quality, not model accuracy. Tigramite provides PCMCI+, ParCorr and GPDC; causal-learn provides the PC and GES baselines.

**Duration.** 0:35  ·  **Transition.** Now the AI approach, and the one result that motivates it.

## Slide 6: 04 AI Approach — Observe, then intervene

**Takeaway.** CausalTwin is algorithmic causal AI; the correlation-versus-intervention result shows why observation is not enough.

**Say.** This is algorithmic causal AI, not generative AI. The key example: coolant command and outlet temperature have a Spearman correlation of plus 0.98. Naively, more coolant goes with hotter. But the controller raises the command because the temperature has already risen. When we intervene and force the command, each unit lowers the temperature by about 22 degrees. The sign is the opposite. Correlation alone cannot say what an intervention will do.

**Technical detail (for questions).** The −22.4 °C per unit is a sustained total effect with a 95% CI of [−23.1, −21.6] from the Phase 3 study. The reverse direction, temperature to command, is +0.035 per unit: the controller's response.

**Duration.** 0:40  ·  **Transition.** The six components that make this work, and their numbers.

## Slide 7: 04 AI Components — Six components, measured

**Takeaway.** Every component has quantitative evidence, including where it falls short.

**Say.** Discovery is deliberately presented as hypotheses. At lag zero it finds 17 of 19 true adjacencies, but with 14 false positives, and only 5 of the 17 are correctly oriented. At lag one, recall is 0.91 but precision is 0.19. That is why we test with interventions: 96 candidate edges are audited, and the audit separates direct edges from indirect paths. The decision engine screens on 100 episodes and decides on 400 new ones. Its harmful-action rejections were all confirmed by an independent 1,000-episode reference, and its selections have a maximum regret of 0.0007.

**Technical detail (for questions).** SHD 71 for the primary discovery run. Reliability is reduced for every material effect, so the decision bounds are widened 2× and every recommendation is CONDITIONAL.

**Duration.** 0:50  ·  **Transition.** What this means for the decision itself.

## Slide 8: 05 Impact — Same symptom, opposite outcomes

**Takeaway.** Under the same symptom, one action clearly helps and another clearly harms; CausalTwin separates them.

**Say.** Here are all seven tested actions under cooling blockage. Cleaning the exchanger gives plus 0.422 with a decision lower bound of 0.385. Forcing coolant to 90 or 100 percent is harmful, and the engine rejects it rather than averaging it away. The value is moving from fault prediction to intervention evaluation, comparing alternatives, and making uncertainty visible. We claim no savings, because no plant costs or field outcomes were measured.

**Technical detail (for questions).** ARR is a probability difference, not a percentage. The decision lower bound is a conservative ranking objective, not a certified guarantee.

**Duration.** 0:40  ·  **Transition.** What makes this different, and what it does not claim.

## Slide 9: 05 Differentiators and honest limits

**Takeaway.** The differentiator is the chain from discovery to tested interventions to cautious decisions, with its limits stated openly.

**Say.** The differentiators are the full chain: a known structural model, discovery scored honestly, interventions to separate correlation from effect, paired experiments, independent confirmation, and decisions that are conditional, robust or weighted and that reject harm. Equally important are the limits. The model is synthetic. Scenario diagnosis is not automated. Probabilities are supplied by the operator. The intervals do not capture all model uncertainty. That is why the honest claim is a reproducible decision-support prototype, ready for validation on real telemetry.

**Technical detail (for questions).** The 2× reliability widening is a policy heuristic. Phase 3 coverage in cooling blockage was 0.696, which is why reliability is reduced there.

**Duration.** 0:40  ·  **Transition.** Let me show it live.

## Slide 10: 05 Demo — Nine steps through the live console

**Takeaway.** The judge can verify every key number in the real deployed product in under two minutes.

**Say.** Open the live console and go to the Decision Console. Choose the known scenario, cooling blockage, and run. CLEAN_EXCHANGER is selected as a conditional recommendation, with ARR 0.4216 and lower bound 0.3851 on 400 confirmation episodes. In the alternatives table, both forced-coolant actions are marked rejected, harmful. Then switch to robust or weighted mode and open the reasoning trace and warnings.

**Technical detail (for questions).** The free Render backend may take about a minute to wake after inactivity. The screenshots on this slide were captured from the live deployment.

**Duration.** 0:40  ·  **Transition.** Finally, the AI-track checklist.

## Slide 11: AI Track Checklist 1/2 — Models, provider, data, training

**Takeaway.** Transparent technical facts: what each method is, no external AI provider, synthetic data with per-phase sizes, no training.

**Say.** For the checklist: the methods are a structural model, a discovery algorithm, statistical tests, estimators and a decision policy, not trained neural models. No LLM or external AI provider is used. All data is synthetic, and sizes are listed per experiment rather than added together. Nothing was fine-tuned, and the times listed are experiment run times, not training.

**Technical detail (for questions).** Optimizer 15.3 s, validation 24.5 s, Phase 3 run 37.3 s, all on a local CPU.

**Duration.** 0:25  ·  **Transition.** And the runtime facts.

## Slide 12: AI Track Checklist 2/2 — Tokens, latency, hardware, pipeline type

**Takeaway.** Zero LLM tokens, observed request timings, CPU only, and no embeddings, RAG or agents.

**Say.** No tokens are used, because there is no LLM inference. The timings are individual observed requests from two smoke-test runs against the public deployment, so they are observations, not a benchmark. Everything runs on CPU. There are no embeddings, vector database, RAG or agents. CausalTwin is an algorithmic causal-AI system that tests interventions, quantifies uncertainty and rejects harmful actions. Thank you.

**Technical detail (for questions).** The 157 MB RSS figure is a local macOS measurement during a defined smoke-test sequence, not a Render production figure.

**Duration.** 0:25  ·  **Transition.** Close, then questions.

