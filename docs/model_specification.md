# CausalTwin — Model Specification (Phase 1)

This document specifies the structural causal model (SCM) behind the compressor
cooling-loop digital twin. The code is the executable form of this document:
equations live in `backend/causaltwin/simulator/structural_equations.py` and every
coefficient in `backend/causaltwin/simulator/parameters.py`.

> **Scope of validity.** The SCM is a physically *motivated* synthetic model. Its
> ground-truth graph and interventional effects are exact *for the twin*. They are
> not calibrated against a real compressor and are not evidence about real plants.

## 1. Time, units and conventions

* One timestep = **1 minute**. An episode records 720 steps (12 h) by default after a
  discarded **120-step warm-up** that lets thermal states settle.
* `X_t` is the latent (true) value at step `t`. Observed telemetry is
  `X̃_t = clip(X_t + σ^sens_X · ε^sens_{X,t})` (§6).
* `U_{X,t} ~ N(0, 1)` i.i.d. is the structural noise of `X` unless stated otherwise.
  All noise is pre-sampled per episode before simulation (§7).
* `clip(x, a, b) = min(max(x, a), b)`; `softplus(x) = log(1 + eᵡ)`; `σ(x) = 1/(1 + e⁻ˣ)`.
* Context schedules `m_A(t)`, `s_L(t)`, `r_η(t)`, `r_B(t)`, `r_W(t)` are **exogenous**:
  sampled once per episode from the scenario (§5) and not affected by any variable.

## 2. Causal graph

Edges are `source[t − lag] → target[t]`. Lag-0 edges form a DAG (checked in code and
tests); feedback acts only through lag-1 edges. The machine-readable graph is
`data/metadata/ground_truth_dag.json`, generated from the mechanism registry.

**Contemporaneous (lag 0)** — parents of each variable

| Child | Contemporaneous parents |
|---|---|
| `inlet_temperature` | `ambient_temperature` |
| `motor_current` | `operating_load`, `bearing_wear` |
| `heat_generation` | `motor_current`, `operating_load` |
| `effective_coolant_flow` | `coolant_command`, `pump_efficiency`, `blockage_index` |
| `coolant_pressure` | `coolant_command`, `pump_efficiency`, `effective_coolant_flow` |
| `outlet_temperature` | `inlet_temperature`, `heat_generation`, `effective_coolant_flow` |
| `vibration` | `operating_load`, `bearing_wear` |
| `bearing_temperature` | `outlet_temperature`, `bearing_wear`, `operating_load` |
| `failure_risk` | `outlet_temperature`, `bearing_temperature`, `vibration`, `motor_current`, `effective_coolant_flow`, `coolant_pressure` |
| `failure_event` | `failure_risk` |

`ambient_temperature`, `operating_load`, `pump_efficiency`, `blockage_index`, `bearing_wear` and
`coolant_command` have no contemporaneous parents.

**Lagged (lag 1)**

* Autoregressive: `ambient_temperature`, `operating_load`, `pump_efficiency`,
  `blockage_index`, `bearing_wear`, `coolant_command`, `inlet_temperature`,
  `outlet_temperature`, `bearing_temperature`.
* Cross-lagged: `outlet_temperature[t−1] → coolant_command[t]` (feedback controller) and
  `operating_load[t−1] → bearing_wear[t]` (load-driven wear).

The summary graph therefore contains the feedback cycle
`coolant_command → effective_coolant_flow → outlet_temperature → coolant_command`, which is
acyclic once unrolled in time. `failure_event` has no children: the realised event never
feeds back into risk or physics.

## 3. Structural equations

Default parameter values are listed with each equation (symbol = `parameters.py` field).

### 3.1 Ambient temperature `A` [°C] — root (exogenous schedule)

$$A_t = A_{t-1} + k_A\,(m_A(t) - A_{t-1}) + s_A U_{A,t}, \qquad m_A(t) = \mu_A + a_A \sin\!\big(2\pi (t+\phi)/1440\big)$$

* Parents: lag `A`; context `m_A` (diurnal target). `k_A = 0.05`, `s_A = 0.08 °C`.
* Episode draws: `μ_A ~ U(22, 30)`, `a_A ~ U(2, 5)`, `φ ~ U(0, 1440)` — identical in every scenario.
* Assumption: weather is not affected by the plant. Effect: none upstream.

### 3.2 Operating load `L` [fraction of rated] — operational driver

$$L_t = \mathrm{clip}\big(L_{t-1} + k_L (s_L(t) - L_{t-1}) + s_L^{\varepsilon} U_{L,t},\; 0.05,\; 1.4\big)$$

* Parents: lag `L`; context `s_L` (production setpoint). `k_L = 0.08`, `s^ε_L = 0.008`.
* `s_L(t)`: piecewise-constant levels `base + N(0, 0.06²)` clipped to `[0.3, 0.95]` with
  dwell times `U{90..240}` steps; in `OVERLOAD_CONDITION` an additive linear ramp to a peak
  of 1.10–1.25 is superimposed. First-order tracking means no instantaneous jumps.

### 3.3 Pump efficiency `η` [fraction] — health state

$$\eta_t = \mathrm{clip}\big(\eta_{t-1} - r_\eta(t) + s_\eta U_{\eta,t},\; 0.2,\; 1\big)$$

* `r_η(t) = 0` before onset, constant rate afterwards (`PUMP_DEGRADATION`: onset
  `U(60,180)`, rate `U(9e-4, 1.25e-3)` per step). `s_η = 8e-4`.

### 3.4 Blockage index `B` [fraction] — health state (self-accelerating fouling)

$$B_t = \mathrm{clip}\big(B_{t-1} + r_B(t)\,(1 + c_B B_{t-1}) + s_B U_{B,t},\; 0,\; 0.95\big)$$

* `c_B = 1` (deposits trap more deposits), `s_B = 5e-4`. `COOLING_BLOCKAGE`: onset `U(60,180)`,
  rate `U(8e-4, 1.2e-3)` → `B ≈ 0.7–0.9` by episode end.

### 3.5 Bearing wear `W` [fraction] — health state, monotone

$$W_t = \mathrm{clip}\big(W_{t-1} + r_W(t)(1 + c_W W_{t-1}) + k_{WL} L_{t-1}^2 + s_W |U_{W,t}|,\; 0,\; 1\big)$$

* Parents: lag `W`, lag `L`. `c_W = 2`, `k_WL = 2e-5`, `s_W = 3e-5` (half-normal increments:
  wear never decreases on its own). `BEARING_WEAR`: `W_0 ~ U(0.2, 0.3)`, onset `U(0, 60)`,
  rate `U(3.5e-4, 5.5e-4)`.
* Expected effects: `∂W/∂L_{t-1} > 0`.

### 3.6 Coolant command `u` [fraction] — feedback controller

$$u^{*}_t = \mathrm{clip}\big(u_0 + K_p (T^{out}_{t-1} - T_{set}),\, u_{lo},\, u_{hi}\big),\qquad
u_t = \mathrm{clip}\big(u_{t-1} + g (u^{*}_t - u_{t-1}) + s_u U_{u,t},\; u_{lo},\; u_{hi}\big)$$

* Parents: lag `u`, lag `T_out`. `u_0 = 0.5`, `K_p = 0.04 /°C`, `T_set = 35 °C`, slew `g = 0.3`,
  `s_u = 0.01`, authority band `[u_lo, u_hi] = [0.40, 0.80]` (output limiter).
* Assumption: the automatic controller is capped at 0.8 (energy/wear policy); a manual
  `do(u = x)` may use the full `[0, 1]` range. `u_lo = 0.40` keeps healthy-plant flow above the
  low-flow alarm.
* This edge is the reason observational correlation between `u` and `T_out` is *positive* while
  the causal effect of `u` on `T_out` is *negative* (see `docs/validation_report.md`).

### 3.7 Inlet temperature `T_in` [°C] — chiller supply

$$T^{in}_t = T^{in}_{t-1} + k_{in}\,(a_0 + a_1 A_t - T^{in}_{t-1}) + s_{in} U_{in,t}$$

* `a_0 = 12 °C`, `a_1 = 0.5`, `k_in = 0.1`, `s_in = 0.1`. Expected `∂T_in/∂A > 0` (steady-state gain 0.5).

### 3.8 Motor current `I` [A]

$$I_t = \max\big(0,\; I_0 + I_L L_t^{\,n} (1 + c_I W_t) + s_I U_{I,t}\big)$$

* `I_0 = 20 A` (no-load magnetising current), `I_L = 80 A`, `n = 1.15`, `c_I = 0.25`
  (friction of a worn bearing raises torque), `s_I = 1 A`. Rated current 100 A ≈ load 1.0.
* Effects: `∂I/∂L > 0`, `∂I/∂W > 0`.

### 3.9 Heat generation `H` [kW]

$$H_t = \max\big(0,\; q_{cu} (I_t / I_{rated})^2 + q_c L_t + s_H U_{H,t}\big)$$

* Copper (I²R) loss `q_cu = 18 kW` at rated current; compression heat `q_c = 30 kW` per unit load;
  `s_H = 0.3 kW`. Effects: `∂H/∂I > 0`, `∂H/∂L > 0`.

### 3.10 Effective coolant flow `Q` [L/min]

$$Q_t = \max\big(0,\; Q_{max}\, u_t\, \eta_t\, (1 - B_t)^{\gamma} + s_Q U_{Q,t}\big)$$

* `Q_max = 75 L/min`, `γ = 1.5` (flow area loss with an increasingly turbulent restriction),
  `s_Q = 0.8`. Effects: `∂Q/∂u > 0`, `∂Q/∂η > 0`, `∂Q/∂B < 0`.

### 3.11 Coolant pressure `P` [bar] — pump curve

$$P_t = \max\big(0,\; P_s + h_0 (u_t \eta_t)^2 - h_1 (Q_t/Q_{max})^2 + s_P U_{P,t}\big)$$

* Static head `P_s = 1 bar`; shut-off head `h_0 = 4 bar` scales with (speed × efficiency)²
  (affinity law); `h_1 = 2.5 bar` describes head falling with delivered flow; `s_P = 0.02`.
* Parents: `u`, `η`, `Q`. Blockage acts on pressure **only through flow**: a restriction lowers
  `Q`, moving the pump up its curve, so pressure rises. A degraded pump lowers the shut-off head,
  so pressure falls. This gives blockage and pump wear opposite pressure signatures.

### 3.12 Outlet temperature `T_out` [°C] — lumped energy balance

$$T^{*}_t = T^{in}_t + \frac{H_t}{c_w (Q_t + Q_p)},\qquad
T^{out}_t = T^{out}_{t-1} + \frac{T^{*}_t - T^{out}_{t-1}}{\tau_{out}} + s_{out} U_{out,t}$$

* `c_w = 4.18/60 kW per (L/min·K)` (water), passive rejection `Q_p = 4 L/min`-equivalent (keeps the
  balance finite at zero flow), thermal time constant `τ_out = 8 min`, `s_out = 0.1 °C`.
* Effects: `∂T/∂H > 0`, `∂T/∂Q < 0`, `∂T/∂T_in > 0`.

### 3.13 Vibration `V` [mm/s RMS]

$$V_t = (v_0 + v_L L_t^2 + v_W W_t^2)\, \exp(s_V U_{V,t})$$

* `v_0 = 1.2`, `v_L = 1.5`, `v_W = 9`, multiplicative noise `s_V = 0.05`. Healthy ≈ 1.9 mm/s
  (ISO 10816-3 zone A/B); end-of-life wear ≈ 9 mm/s (zone D).

### 3.14 Bearing temperature `T_b` [°C]

$$T^{b*}_t = T^{out}_t + d_b + c_{bW} W_t^{m} (0.5 + L_t) + c_{bL} L_t,\qquad
T^{b}_t = T^{b}_{t-1} + \frac{T^{b*}_t - T^{b}_{t-1}}{\tau_b} + s_b U_{b,t}$$

* `d_b = 8 °C`, `c_bW = 40 °C`, `m = 1.5`, `c_bL = 6 °C`, `τ_b = 12 min`, `s_b = 0.15`.
* Friction heat grows with wear and load; the bearing housing also follows the machine thermal state.

### 3.15 Failure risk `R` [probability over the next 60 min]

$$R_t = \sigma\Big(\beta_0 + \sum_k w_k\, \mathrm{softplus}\big(\pm (X_{k,t} - x_k)/s_k\big)\Big)$$

| Stressor `X_k` | direction | threshold `x_k` | scale `s_k` | weight `w_k` | rationale |
|---|---|---|---|---|---|
| `outlet_temperature` | + | 48 °C | 3 °C | 1.0 | coolant/jacket over-temperature |
| `bearing_temperature` | + | 80 °C | 5 °C | 1.0 | lubricant degradation above ~80 °C |
| `vibration` | + | 4.5 mm/s | 1.0 | 1.0 | ISO 10816-3 zone B/C boundary |
| `motor_current` | + | 100 A | 5 A | 1.0 | sustained over-current (rating) |
| `effective_coolant_flow` | − | 22 L/min | 4 | 1.0 | low-flow alarm: local hot spots |
| `coolant_pressure` | + | 3.0 bar | 0.2 | 0.6 | discharge over-pressure: seal/gasket stress |

* `β_0 = −4.6` → `R ≈ 1 %` per hour when every stressor is in its healthy range.
* The softplus hinge contributes ≈0 well inside the healthy range and grows ~linearly in the logit
  beyond the threshold; every term is monotone in its stress direction (unit-tested).
* Thresholds are engineering-style alarm limits chosen from the variable's physical meaning
  *before* looking at scenario outcomes. Weights are 1.0 for primary failure mechanisms and 0.6 for
  the secondary pressure mechanism. Calibration changes made during development are recorded in §8.
* No noise: given its parents, risk is deterministic. `failure_event` is **not** a parent.

### 3.16 Failure event `F` [binary]

$$h_t = 1 - (1 - R_t)^{1/60},\qquad F_t = \mathbb{1}[U^{F}_t < h_t],\quad U^F_t \sim \mathcal U(0,1)$$

* `h_t` is the constant per-minute hazard consistent with `R_t` over the 60-min horizon.
* Phase-1 simplification: an event is recorded but does not stop the episode or alter physics
  (a "trip and immediate restart" abstraction). Its frequency matches the implied hazard
  (Poisson–binomial test in the suite).

## 4. Expected directional effects (all verified by tests)

| Intervention | Downstream effect |
|---|---|
| ↑ `coolant_command` (clean exchanger) | ↑ `Q`, ↓ `T_out`, ↓ `T_b` |
| ↑ `coolant_command` (heavily blocked exchanger) | ↑ `P` above the over-pressure limit, ↑ risk |
| ↑ `operating_load` (beyond nominal) | ↑ `I`, ↑ `H`, ↑ `V`, ↑ `T_out`, ↑ `T_b`, ↑ wear rate, ↑ risk |
| ↑ `blockage_index` | ↓ `Q`, ↑ `P`, ↑ `T_out`, ↑ risk |
| ↓ `pump_efficiency` | ↓ `Q`, ↓ `P`, ↑ `T_out`, ↑ risk |
| ↑ `bearing_wear` | ↑ `V`, ↑ `T_b`, ↑ `I`, ↑ risk |
| any `do(X)` | all non-descendants of `X` bit-for-bit unchanged |

## 5. Scenarios

Scenarios change **only the exogenous context distribution**, never the equations.

| Scenario | Context changes |
|---|---|
| `NORMAL_OPERATION` | healthy states (`η₀∈[0.90,0.97]`, `B₀∈[0.02,0.08]`, `W₀∈[0.02,0.10]`), load base `U(0.55,0.75)` |
| `COOLING_BLOCKAGE` | fouling onset `U(60,180)`, rate `U(8e-4,1.2e-3)` |
| `PUMP_DEGRADATION` | efficiency loss onset `U(60,180)`, rate `U(9e-4,1.25e-3)` |
| `BEARING_WEAR` | `W₀∈[0.2,0.3]`, onset `U(0,60)`, rate `U(3.5e-4,5.5e-4)` |
| `OVERLOAD_CONDITION` | load base `U(0.65,0.75)`, ramp from `U(120,240)` over `U(60,120)` steps to `U(1.10,1.25)` |

## 6. Measurement model

Observed values add independent Gaussian sensor noise (σ per variable in
`variables.py`, e.g. 0.2 °C for temperatures, 1 A for current, 0.5 L/min for flow) and are clipped
to physical ranges. `coolant_command` (a command), `failure_risk` and `failure_event` are recorded
exactly. Health indices (`pump_efficiency`, `blockage_index`, `bearing_wear`) are reported with
σ = 0.01, as if estimated by a condition-monitoring system.

## 7. Interventions (do-operator) and paired simulation

* `do(X = x)` on window `[t₀, t₁)` replaces mechanism `f_X` by the constant `x` at those steps.
  Parents of `X` keep evolving; children read `x` through their own unchanged equations. A state
  variable resumes its dynamics from `x` after the window.
* Outcomes (`failure_risk`, `failure_event`) cannot be intervened on; values must lie in the
  variable's physical range; windows on one variable may not overlap.
* Every exogenous draw (`U`, sensor noise, event uniforms, episode context) is sampled **before**
  simulation from a per-episode generator seeded by `SeedSequence(seed, spawn_key=(scenario, index))`.
  Baseline and intervened runs consume identical draws (common random numbers), so the paired
  difference is the effect of the intervention on that exact episode. Consequently, all
  non-descendants of the intervened variable are bit-for-bit identical — a property tested for
  seven different interventions.
* Effect summary: mean `failure_risk` over the evaluation window, absolute and relative risk
  reduction, and a paired-t 95 % CI across episodes. The CI quantifies Monte Carlo variation of the
  simulator only, not model uncertainty.

## 8. Calibration log (honest record)

The following changes were made after inspecting simulated behaviour; each fixes a physical
inconsistency rather than tuning for a target number:

1. `coolant_pressure` originally entered risk as a *low*-pressure (cavitation) term with threshold
   1.25 bar. Low discharge pressure also occurs whenever the controller simply runs the pump slowly,
   so the term penalised healthy low-load operation. Replaced by a discharge **over-pressure** term.
2. The over-pressure limit was first 2.6 bar, which a *clean* loop reaches at 100 % pump speed — a
   design flaw. Moved to 3.0 bar so full speed is safe for a clean exchanger.
3. `Q_max` 90 → 75 L/min and controller minimum 0.25 → 0.40: the first design had a thermal margin so
   large that a 60 % loss of pump efficiency had no thermal consequence, and the controller could
   throttle a healthy plant below its own low-flow alarm.
4. The controller originally allowed actuator noise to push the command outside its authority band;
   an output limiter was added (found by a failing test).

Pump degradation remains the mildest fault (late-episode risk ≈ 6× normal, versus ≈ 30–70× for the
other faults; see `docs/validation_report.md`): the loop keeps substantial cooling margin. This is reported as-is.

## 9. Known limitations

See the README ("Limitations") — notably: no real-plant calibration, single-equipment scope,
non-absorbing failure events, Gaussian/independent noise, and hard interventions only.
