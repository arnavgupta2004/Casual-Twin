"""Physical and statistical parameters of the structural causal model.

All coefficients of the structural equations live in one frozen dataclass so
that a simulation is fully determined by ``(parameters, episode context,
exogenous noise, interventions)``. The rationale for each value is documented
in ``docs/model_specification.md``; the comments here are short reminders.

One timestep is one minute of plant time.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class SimulationParameters:
    """Coefficients of the compressor cooling-loop structural equations."""

    # --- time ---------------------------------------------------------------
    dt_minutes: float = 1.0
    risk_horizon_steps: int = 60  # failure_risk = P(failure within next 60 min)
    warmup_steps: int = 120  # discarded burn-in so thermal states start near equilibrium

    # --- ambient temperature (first-order tracking of a diurnal target) -----
    ambient_reversion: float = 0.05
    ambient_noise_sd: float = 0.08  # degC per step

    # --- operating load (first-order tracking of a production setpoint) -----
    load_reversion: float = 0.08
    load_noise_sd: float = 0.008
    load_min: float = 0.05
    load_max: float = 1.4

    # --- coolant controller (proportional, rate-limited, limited authority) --
    coolant_base: float = 0.5
    coolant_setpoint_c: float = 35.0  # target outlet temperature
    coolant_gain_per_c: float = 0.04  # command increase per degC above setpoint
    coolant_auto_min: float = 0.40  # keeps flow above the low-flow alarm in healthy operation
    coolant_auto_max: float = 0.80  # automatic authority cap; manual do() may exceed it
    coolant_slew: float = 0.3  # fraction of the gap to target closed per step
    coolant_noise_sd: float = 0.01

    # --- pump efficiency (degradation random walk) --------------------------
    pump_noise_sd: float = 0.0008
    pump_min: float = 0.2
    pump_max: float = 1.0

    # --- heat-exchanger blockage (self-accelerating fouling) ----------------
    blockage_feedback: float = 1.0
    blockage_noise_sd: float = 0.0005
    blockage_max: float = 0.95

    # --- bearing wear (load-dependent, self-accelerating, monotone) ---------
    wear_feedback: float = 2.0
    wear_load_coeff: float = 2.0e-5  # per step per (load^2)
    wear_noise_scale: float = 3.0e-5  # half-normal increment scale

    # --- coolant inlet temperature (chiller supply) --------------------------
    inlet_base_c: float = 12.0
    inlet_ambient_gain: float = 0.5
    inlet_reversion: float = 0.1
    inlet_noise_sd: float = 0.1

    # --- motor current -------------------------------------------------------
    current_no_load_a: float = 20.0
    current_load_coeff_a: float = 80.0
    current_load_exponent: float = 1.15
    current_wear_coeff: float = 0.25  # +25% load current at end-of-life wear
    current_noise_sd: float = 1.0
    current_rated_a: float = 100.0

    # --- heat generation -----------------------------------------------------
    heat_copper_kw: float = 18.0  # copper losses at rated current
    heat_compression_kw: float = 30.0  # compression heat per unit load
    heat_noise_sd: float = 0.3

    # --- effective coolant flow ---------------------------------------------
    flow_max_lpm: float = 75.0
    flow_blockage_exponent: float = 1.5
    flow_noise_sd: float = 0.8

    # --- coolant pressure (pump curve) --------------------------------------
    pressure_static_bar: float = 1.0
    pressure_shutoff_head_bar: float = 4.0
    pressure_flow_coeff_bar: float = 2.5
    pressure_noise_sd: float = 0.02

    # --- outlet temperature (lumped thermal energy balance) -----------------
    coolant_heat_capacity_kw_per_lpm_k: float = 4.18 / 60.0  # water: rho*cp per (L/min)
    passive_flow_equiv_lpm: float = 4.0  # passive heat rejection when coolant flow is ~0
    outlet_time_constant: float = 8.0  # minutes
    outlet_noise_sd: float = 0.1

    # --- vibration -----------------------------------------------------------
    vib_base: float = 1.2
    vib_load_coeff: float = 1.5
    vib_wear_coeff: float = 9.0
    vib_noise_sd: float = 0.05  # multiplicative (log-scale) noise

    # --- bearing temperature -------------------------------------------------
    bearing_offset_c: float = 8.0
    bearing_wear_coeff_c: float = 40.0
    bearing_wear_exponent: float = 1.5
    bearing_load_coeff_c: float = 6.0
    bearing_time_constant: float = 12.0
    bearing_noise_sd: float = 0.15

    # --- failure risk (logistic model over threshold exceedances) -----------
    risk_intercept: float = -4.6  # sigmoid(-4.6) ~= 1 % when every term is at rest
    risk_outlet_ref_c: float = 48.0
    risk_outlet_scale_c: float = 3.0
    risk_outlet_weight: float = 1.0
    risk_bearing_ref_c: float = 80.0
    risk_bearing_scale_c: float = 5.0
    risk_bearing_weight: float = 1.0
    risk_vibration_ref: float = 4.5  # ISO 10816-3 zone B/C boundary (group 2, rigid)
    risk_vibration_scale: float = 1.0
    risk_vibration_weight: float = 1.0
    risk_current_ref_a: float = 100.0
    risk_current_scale_a: float = 5.0
    risk_current_weight: float = 1.0
    risk_flow_ref_lpm: float = 22.0  # low-flow alarm
    risk_flow_scale_lpm: float = 4.0
    risk_flow_weight: float = 1.0
    risk_pressure_ref_bar: float = 3.0  # discharge over-pressure alarm (seal/gasket stress)
    risk_pressure_scale_bar: float = 0.2
    risk_pressure_weight: float = 0.6

    def to_dict(self) -> dict[str, Any]:
        """Return the parameters as a plain dictionary (for provenance metadata)."""
        return asdict(self)


DEFAULT_PARAMETERS = SimulationParameters()
