# Architecture (Phase 1)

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
│   └── utils/logging.py            JSON-lines structured logging
├── app/                            FastAPI service (thin adapter over the engine)
│   ├── main.py                     app factory, exception → HTTP mapping
│   ├── api/routes.py               endpoints
│   ├── schemas/simulator.py        Pydantic request/response models
│   ├── services/simulator_service.py  request → engine translation, size limits
│   └── core/config.py              environment-driven settings (CAUSALTWIN_*)
└── tests/                          scientific + contract tests
scripts/                            generate_dataset.py, validate_simulator.py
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
   scoring and tests. Phase-2 discovery code must take only telemetry as input.

## Extension points for later phases

* `causaltwin/discovery/` — consume observed telemetry, emit a graph; score against `graph.py`.
* `causaltwin/estimation/` — effect estimation from observational data, compared against the paired
  simulator effects from `interventions.py` (which serve as ground truth).
* `causaltwin/optimization/` — search over `ACTIONABLE_VARIABLES` using `compare_interventions` as the
  oracle in the twin, or a learned model for real data.
* Soft/shift interventions can be added in `do_operator.py` without touching the equations.
