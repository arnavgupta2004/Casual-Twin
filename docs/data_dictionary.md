# Data Dictionary

Telemetry CSVs (`data/samples/sample_telemetry.csv`, `data/generated/telemetry_seed*.csv`) are in
long format: one row per `(episode_id, timestep)`. This table is generated from
`backend/causaltwin/simulator/variables.py` and the mechanism registry.

## Identifier columns

| Column | Type | Meaning |
|---|---|---|
| `episode_id` | string | `<scenario>-s<seed>-e<index>`; uniquely identifies the episode and its random stream |
| `scenario` | string | one of `NORMAL_OPERATION`, `COOLING_BLOCKAGE`, `PUMP_DEGRADATION`, `BEARING_WEAR`, `OVERLOAD_CONDITION` |
| `timestep` | int | recorded step index, 0-based, contiguous per episode (warm-up excluded) |
| `time_minutes` | float | `timestep × 1 min` |

## Variables

`σ sensor` is the standard deviation of additive measurement noise in the *observed* files
(0 = recorded exactly). Parents are the ground-truth causal parents (`[t-1]` = previous step);
they are documented for evaluation and must not be fed to discovery algorithms.

| Variable | Unit | Role | Physical range | σ sensor | do() allowed | Actionable | Ground-truth parents | Meaning |
|---|---|---|---|---|---|---|---|---|
| `ambient_temperature` | degC | environment | [-10, 55] | 0.2 | yes | no | `ambient_temperature[t-1]` | Air temperature around the compressor skid; drives the chiller supply temperature. |
| `operating_load` | fraction of rated | control | [0, 1.5] | 0.005 | yes | yes | `operating_load[t-1]` | Compressor duty as a fraction of rated throughput (1.0 = nameplate). |
| `coolant_command` | fraction | control | [0, 1] | 0 | yes | yes | `coolant_command[t-1]`, `outlet_temperature[t-1]` | Coolant pump speed command issued by the cooling controller (0 = off, 1 = max). |
| `pump_efficiency` | fraction | health_state | [0, 1] | 0.01 | yes | yes | `pump_efficiency[t-1]` | Hydraulic efficiency of the coolant pump relative to a new pump (1.0 = as new). |
| `blockage_index` | fraction | health_state | [0, 1] | 0.01 | yes | yes | `blockage_index[t-1]` | Fraction of heat-exchanger flow area lost to fouling (0 = clean, 1 = fully blocked). |
| `bearing_wear` | fraction | health_state | [0, 1] | 0.01 | yes | yes | `bearing_wear[t-1]`, `operating_load[t-1]` | Normalised bearing degradation index (0 = new, 1 = end of life). |
| `inlet_temperature` | degC | process | [-5, 60] | 0.2 | yes | no | `ambient_temperature`, `inlet_temperature[t-1]` | Coolant supply temperature entering the compressor jacket. |
| `motor_current` | A | process | [0, 200] | 1 | yes | no | `operating_load`, `bearing_wear` | RMS drive-motor current; rated current is 100 A. |
| `heat_generation` | kW | process | [0, 150] | 0.5 | yes | no | `motor_current`, `operating_load` | Heat released into the compressor body (motor copper losses + compression heat). In a real plant this is a soft-sensor estimate. |
| `effective_coolant_flow` | L/min | process | [0, 100] | 0.5 | yes | no | `coolant_command`, `pump_efficiency`, `blockage_index` | Coolant volumetric flow actually delivered through the heat exchanger. |
| `coolant_pressure` | bar | process | [0, 6] | 0.02 | yes | no | `coolant_command`, `pump_efficiency`, `effective_coolant_flow` | Coolant pump discharge pressure (gauge). |
| `outlet_temperature` | degC | process | [-5, 150] | 0.2 | yes | no | `inlet_temperature`, `heat_generation`, `effective_coolant_flow`, `outlet_temperature[t-1]` | Coolant temperature leaving the compressor jacket; proxy for the machine thermal state. |
| `vibration` | mm/s | process | [0, 40] | 0.1 | yes | no | `operating_load`, `bearing_wear` | Broadband RMS vibration velocity at the drive-end bearing housing. |
| `bearing_temperature` | degC | process | [-5, 200] | 0.3 | yes | no | `outlet_temperature`, `bearing_wear`, `operating_load`, `bearing_temperature[t-1]` | Drive-end bearing temperature. |
| `failure_risk` | probability | outcome | [0, 1] | 0 | no | no | `outlet_temperature`, `bearing_temperature`, `vibration`, `motor_current`, `effective_coolant_flow`, `coolant_pressure` | Simulator probability that the compressor trips/fails within the next risk horizon (60 timesteps = 60 minutes). |
| `failure_event` | binary | outcome | [0, 1] | 0 | no | no | `failure_risk` | Realised failure/trip indicator at this timestep, sampled from the per-step hazard implied by failure_risk. |

## Files written by `scripts/generate_dataset.py`

| File | Content |
|---|---|
| `<stem>.csv` | observed telemetry (sensor noise applied) — the input for future causal discovery |
| `<stem>_latent.csv` | noise-free latent states (only with `--include-latent`; evaluation only) |
| `<stem>_episode_contexts.csv` | per-episode sampled scenario parameters (onsets, rates, initial states) |
| `<stem>_metadata.json` | seed, sizes, versions, full parameter set, scenario risk summary |
| `data/metadata/ground_truth_dag.json` | ground-truth causal graph — **evaluation only** |

## Semantics of the outcome columns

* `failure_risk` — model probability of a failure/trip within the next 60 minutes, computed from the
  current latent physical state (§3.15 of the model specification). It is the simulator's ground-truth
  risk, not an estimate.
* `failure_event` — Bernoulli draw at the per-minute hazard `1 − (1 − failure_risk)^(1/60)`. It never
  influences any other variable. Episodes continue after an event (Phase-1 simplification).
