# Architecture (Phases 1–2)

```
backend/
├── causaltwin/                     scientific engine (no web dependencies)
│   ├── simulator/
│   │   ├── variables.py            variable catalogue: units, ranges, sensor noise, intervenability
│   │   ├── parameters.py           frozen dataclass with every model coefficient
│   │   ├── structural_equations.py mechanism registry (one equation per variable) + guarded inputs
│   │   ├── dynamics.py             exogenous schedules, noise bank layout, episode batching
│   │   ├── scenarios.py            five scenarios = five exogenous-context distributions
│   │   ├── episodes.py             deterministic per-episode seeding and batch construction
│   │   ├── digital_twin.py         forward simulator (lock-step over episodes) + observation model
│   │   ├── do_operator.py          Intervention spec and validation
│   │   ├── interventions.py        simulate_baseline / simulate_intervention / compare_interventions
│   │   └── graph.py                ground-truth DAG derived from the registry (evaluation only)
│   ├── data/
│   │   ├── generator.py            telemetry tables and CSV export
│   │   ├── schemas.py              column schema
│   │   └── validation.py           integrity checks + descriptive statistics
│   ├── discovery/                  Phase 2: observational discovery (NEVER sees the ground truth)
│   │   ├── config.py               14 discovery variables, exclusions, PCMCI+/static configs
│   │   ├── data_adapter.py         telemetry -> validated per-episode arrays (EpisodeData)
│   │   ├── preprocessing.py        pooled z-score, windows, first differences (sensitivity)
│   │   ├── pcmci_plus.py           PCMCI+ via Tigramite (multiple-dataset mode), BH pruning, alpha selection
│   │   ├── nonlinear.py            GPDC CI test (GP regression + distance correlation)
│   │   ├── static_baselines.py     two-slice PC / GES via causal-learn
│   │   ├── graph_parser.py         Tigramite / causal-learn output -> typed graphs (marks preserved)
│   │   ├── result_schemas.py       TimeSeriesGraph, StaticGraph, DiscoveryResult, EdgeType
│   │   ├── serialization.py        JSON/CSV output, package versions, environment
│   │   └── base.py                 discover(): method dispatch
│   ├── evaluation/                 Phase 2: scoring against ground truth (may read it)
│   │   ├── ground_truth.py         induced 14-variable reference, 49-edge two-slice reference
│   │   ├── graph_metrics.py        skeleton / lagged metrics, SHD, two-slice evaluation
│   │   ├── orientation_metrics.py  orientation status, coverage vs accuracy
│   │   ├── bootstrap.py            episode-level resampling, edge stability
│   │   ├── sensitivity.py          data generation incl. noise scaling and latent ORACLE ablation
│   │   └── benchmark.py            experiment cells, process-pool runner
│   └── utils/logging.py            JSON-lines structured logging
├── app/                            FastAPI service (thin adapter over the engine)
│   ├── main.py                     app factory, exception → HTTP mapping
│   ├── api/routes.py               endpoints
│   ├── schemas/simulator.py        Pydantic request/response models
│   ├── services/simulator_service.py  request → engine translation, size limits
│   └── core/config.py              environment-driven settings (CAUSALTWIN_*)
└── tests/                          scientific + contract tests
scripts/                            generate_dataset.py, validate_simulator.py,
                                    run_discovery.py, benchmark_discovery.py
data/{samples,metadata,generated}   committed sample, ground-truth DAG, git-ignored large outputs
docs/                               specification, data dictionary, validation report
```

## Key design decisions

1. **Single source of truth for the causal structure.** Each `Mechanism` declares its
   contemporaneous parents, lagged parents, exogenous context inputs and noise kind. The
   ground-truth DAG JSON is *generated* from this registry, and `StepInputs` raises if an equation
   reads anything it did not declare. A test records every input actually read during simulation and
   asserts it equals the declaration, so the documented graph cannot silently drift from the code.

2. **Exogenous randomness is pre-sampled.** An episode = (context, noise bank). Interventions change
   mechanisms only, so baseline/intervention pairs share every random draw. This gives exact
   unit-level counterfactual pairs inside the twin and makes non-descendants bit-identical.

3. **Per-episode seeding.** `SeedSequence(seed, spawn_key=(scenario_code, index))` makes an
   episode reproducible independently of batch size, order, or which other scenarios are generated.

4. **Vectorised lock-step simulation.** Mechanisms operate on arrays of shape `(n_episodes,)`; one
   Python loop over time handles a whole batch (≈0.3 s for 100 episodes × 840 steps).

5. **Latent vs observed.** The engine keeps true states (used for risk, interventions and
   evaluation) separate from sensor readings (what a discovery algorithm would see).

6. **Engine/API separation.** `causaltwin` imports nothing from `app`. Route handlers only call the
   service layer, which only calls public engine functions. Handlers are synchronous so FastAPI runs
   CPU-bound simulation in its threadpool.

7. **Evaluation-only ground truth.** `graph.py` and `data/metadata/ground_truth_dag.json` are for
   scoring and tests. Discovery code takes only telemetry as input.

8. **Discovery/evaluation firewall (Phase 2).** `causaltwin.discovery` imports nothing from
   `simulator`, `evaluation`, `data` or `app`. `tests/test_discovery_separation.py` enforces this
   with three checks:
   * a static AST check of every module;
   * a subprocess check of which modules a real discovery run loads;
   * a source-order check that the benchmark loads the reference graph only after `discover()`
     returns.

9. **Episodes are never concatenated.** Each episode is a separate Tigramite dataset
   (`analysis_mode="multiple"`), and the two-slice baselines take one transition per episode.
   Resampling is done over episodes, never over time rows.

10. **Optional research extra.** Tigramite (GPL-3.0-or-later), causal-learn, scikit-learn and dcor
    are a `discovery` extra and are not needed by the API runtime. See `THIRD_PARTY_NOTICES.md`.

## Extension points for later phases

* `causaltwin/estimation/` — effect estimation from observational data, compared against the paired
  simulator effects from `interventions.py` (which serve as ground truth).
* `causaltwin/optimization/` (Phase 4, implemented) — decides among the seven Phase 3 action templates
  and no intervention from a validated evidence package (see `docs/optimization_methodology.md`).
  A continuous search over `ACTIONABLE_VARIABLES`, or a learned model for real data, remains future work.
* Soft/shift interventions can be added in `do_operator.py` without touching the equations.

## Phase 5: operator console

`frontend/` is a React + TypeScript single-page application. It talks to the FastAPI service only
through `frontend/src/api/` and never reads files from the repository. Its layers are
`features → components → hooks → domain/api`. The domain layer holds request construction,
validation, trace grouping and the sensitivity comparison as pure, unit-tested functions. Full
description: [`phase5_frontend.md`](phase5_frontend.md).
