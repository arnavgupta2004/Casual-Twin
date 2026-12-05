# CausalTwin — SNH'26 presentation: claim audit

Every number and factual claim on the slides, with where it comes from. Paths are relative to the repository root. "Live console" means the public deployment at https://causal-twin.onrender.com, which serves the same Phase 4 evidence package as `docs/optimization_artifacts/`.

All results are from a synthetic structural causal model. This qualification applies to every row and is printed in the footer of slides 2–12.

| Slide | Claim | Value | Source path | Qualification |
|---|---|---|---|---|
| 1 | Name, track, title, problem statement | Arnav Gupta · AI · CausalTwin — Causal Intelligence Console · SNH-AI-01 | Project owner's brief; SNH problem statement text | — |
| 1 | Project ID | `[PROJECT ID — TO BE FILLED]` | Not found in any document provided | Placeholder on purpose. The SNH confirmation shows a *Registration* ID (SNH-6LB9DYSW), shown separately and not presented as the Project ID |
| 1, 8 | Clean exchanger benefit under blockage | ARR +0.422 (0.4216), decision LB +0.385 (0.3851) | `docs/optimization_results.md`; `docs/optimization_artifacts/action_effects_confirmatory.csv`; live console | 400 paired confirmation episodes, seed 9191; CONDITIONAL, reliability reduced |
| 1, 8 | Forced coolant 100% under blockage | ARR −0.214 (−0.2137), REJECTED_HARMFUL | `docs/optimization_results.md`; `action_effects_confirmatory.csv`; live console | Harm confirmed by the 1,000-episode offline reference (−0.2172) |
| 2 | Official problem statement | Quoted verbatim | SNH'26 problem statement SNH-AI-01 | — |
| 2 | Outlet temperature under forced coolant | 55.4 → 51.2 °C | `docs/optimization_artifacts/action_variable_effects.csv` (55.35 → 51.17) | Window means over 400 paired episodes |
| 2, 8 | Coolant pressure under forced coolant | 2.91 → 4.28 bar | `action_variable_effects.csv` (2.907 → 4.279); `docs/optimization_results.md` | 3.0 bar is a synthetic-model reference, not a certified safety limit (stated on the slide) |
| 2 | Failure risk under forced coolant | 0.433 → 0.647, rise 0.214 | `action_variable_effects.csv` (0.4332 → 0.6470) | Model risk in probability units |
| 3 | Stakeholder groups and their questions | Five groups | Framing by the project owner | Intended users. No user study or deployment is claimed |
| 3 | Mapping to SNH-AI-01's three asks | Discover · evaluate · recommend | SNH-AI-01 text; `README.md` | — |
| 4 | SCM size | 16 variables, 5 scenario contexts | `README.md`; `docs/data_dictionary.md` | Synthetic |
| 4 | Discovery input | Observed telemetry only, 14 variables | `docs/discovery_results.md` | Ground-truth graph used only for evaluation |
| 4 | Phase methods (PCMCI+, ParCorr, GPDC, PC, GES, BH-FDR; paired do(), bootstrap; screening → confirmation) | — | `docs/discovery_methodology.md`; `docs/causal_effect_methodology.md`; `docs/optimization_methodology.md` | — |
| 4 | Runtime split (offline CLI, FastAPI, browser) | — | `docs/architecture.md`; `docs/phase5_frontend.md`; `docs/deployment_render.md` | Frontend computes no effects; no mock data |
| 5 | Technology list | Python, NumPy, pandas, SciPy, Tigramite, causal-learn, scikit-learn, dcor, FastAPI, Pydantic, Uvicorn, React 19, TypeScript, Vite, Tailwind CSS, Recharts, pytest, Vitest, Render | `backend/requirements*.txt`; `frontend/package.json`; `render.yaml` | Only packages present in the repository are listed |
| 5 | Discovery benchmark size | 250 episodes, 180,000 time points | `docs/discovery_results.md` | 50 episodes per scenario |
| 5, 7 | Response matrix | 7,280 cells per view (14 × 15 × 7 × 5) | `docs/causal_effect_results.md` | Total effects, not direct coefficients |
| 5, 7 | Candidate edge audit | 96 candidates; 22 of 49 supported via indirect paths only | `docs/causal_effect_results.md` (§ edge audit) | Interventional support is not proof of a direct edge |
| 5, 7 | Optimizer coverage | 35 cells; 33 re-run on 400 new episodes | `docs/optimization_results.md` | Screening seed 9090, confirmation seed 9191 |
| 5 | Endpoints and screens | 5 endpoints; 5 screens | `docs/phase5_frontend.md`; `README.md` | — |
| 5, 12 | Tests | 302 backend, 53 frontend | `README.md`; `pytest --collect-only` (302 collected) | Software-engineering evidence, not model accuracy (stated on slide) |
| 5, 12 | Live smoke test | 8/8 checks | `docs/deployment_render.md`; `scripts/smoke_test_deployment.py`; re-run 5 Dec 2026 | — |
| 6 | Observational association | Spearman ρ +0.98 | `docs/causal_effect_results.md` §7; `docs/causal_evidence_artifacts/association_vs_intervention.csv` (0.982) | Pooled observational telemetry |
| 6 | Interventional effect | −22.4 °C per unit, 95% CI [−23.1, −21.6] | `docs/causal_effect_results.md` §7 | Sustained do() contrast, 30 episodes; synthetic model |
| 6, 12 | Not GenAI (no LLM, RAG, agents, NLP, speech, vision, neural training) | — | Repository contents (`backend/requirements*.txt`, `frontend/package.json`) | No such dependency or integration exists |
| 7 | Discovery accuracy, lag 0 | P 0.55, R 0.89; TP 17, FP 14, FN 2 | `docs/discovery_results.md` | Primary run, pc_alpha 0.005, BH-FDR |
| 7 | Discovery accuracy, lag 1 | P 0.19, R 0.91; TP 10, FP 42, FN 1 | `docs/discovery_results.md` | — |
| 7 | SHD; orientation | SHD 71; 5 of 17 correctly oriented | `docs/discovery_results.md` | Orientation coverage 0.47, accuracy 0.63 |
| 7 | Bootstrap replicates | 1,000 | `docs/causal_effect_results.md` | Episode bootstrap |
| 7 | Pairing check | Arms bit-identical before onset | `docs/causal_effect_results.md` (maximum pre-onset difference 0.0) | — |
| 7 | Harm rejections confirmed | 4 / 4 | `docs/optimization_results.md` | Offline 1,000-episode reference, seed 9393 |
| 7 | Selected actions beneficial in reference; regret | 16 / 16; max regret 0.0007 | `docs/optimization_results.md`; `docs/validation_report.md` | The reference never feeds back into decisions |
| 7 | Reliability widening | 2× bounds when reliability is reduced | `docs/optimization_methodology.md` | Heuristic, listed as a limit on slide 9 |
| 8 | ARR of all seven actions under blockage | +0.4216, +0.0687, +0.0020, +0.0013, +0.000053, −0.0656, −0.2137 | `docs/optimization_artifacts/action_effects_confirmatory.csv`; live console | Native, editable PowerPoint chart drawn from these values |
| 8 | No savings claimed | — | — | No plant costs or field outcomes were measured (stated on slide) |
| 9 | Nine limits | Synthetic SCM; no field validation; no automated diagnosis; operator-supplied probabilities; 7 templates; no costs or certified limits; intervals ≠ all model uncertainty; 2× heuristic; discovery errors | `README.md` (limitations); `docs/optimization_methodology.md`; `docs/discovery_results.md` | Stated openly |
| 10 | Demo values | ARR +0.4216, LB +0.3851, n = 400, seed 9191 | Live console (screenshot captured from the deployment for this deck) | Screenshot is unedited apart from cropping columns |
| 10 | Screenshot | Ranked alternatives table | `submission/presentation/source/ui/known_alternatives.png` (crop: `known_alternatives_crop.png`) | Captured with Playwright from the live deployment |
| 11 | Dataset sizes per phase | See slide | `docs/discovery_results.md`; `docs/causal_effect_results.md`; `docs/optimization_results.md` | Listed per experiment, not summed |
| 11 | Experiment run times | Optimizer 15.3 s, validation 24.5 s, Phase 3 run 37.3 s | `docs/optimization_results.md`; `docs/validation_report.md`; `docs/causal_effect_results.md` | Local CPU; not training |
| 12 | Token usage | 0 | Repository contents | No LLM calls exist |
| 12 | Latency, earlier run | 0.91 / 0.50 / 0.54 / 0.96 / 1.03 / 0.48 / 2.36 s | Smoke-test output supplied by the project owner | Single requests, client-side, incl. network; not a benchmark |
| 12 | Latency, re-run 5 Dec 2026 | 3.05 / 0.97 / 4.42 / 1.33 / 0.71 / 1.00 / 4.96 s | `python scripts/smoke_test_deployment.py https://causal-twin.onrender.com` run on 5 Dec 2026 | Same qualification; shows run-to-run variance |
| 12 | Memory | ~157 MB peak API RSS; optimizer peak 579 MB | `docs/deployment_render.md`; `docs/optimization_results.md` | Local macOS measurements, not Render production figures |
| 12 | Hardware | CPU only, no GPU | `render.yaml`; repository contents | — |

## Phrases checked and absent

None of the following appears in the deck, the notes or these documents: "Revolutionizing industrial AI", "Unprecedented accuracy", "Industry-proven", "Fully autonomous maintenance", "Zero-risk decisions".

The deck makes none of these claims: real-world deployment, safety improvements, monetary savings, global optimality, perfect discovery, automatically inferred fault probabilities, 100% reliability, or external validation.
