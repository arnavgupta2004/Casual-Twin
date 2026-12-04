"""Operating scenarios of the compressor cooling loop.

A scenario does not change any structural equation. It only changes the
distribution of the exogenous episode context: initial health states, the
production setpoint profile and the onset/rate of fault progression. This
keeps the causal mechanisms identical across scenarios, which is what a
causal-discovery method pooling data across regimes needs.

Ambient conditions are sampled from the same distribution in every scenario
so that scenario identity is not confounded with weather.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from causaltwin.simulator.dynamics import EpisodeContext, diurnal_profile, onset_rate, piecewise_setpoint, ramp
from causaltwin.simulator.parameters import SimulationParameters

Range = tuple[float, float]


class ScenarioName(str, Enum):
    """The five operating scenarios."""

    NORMAL_OPERATION = "NORMAL_OPERATION"
    COOLING_BLOCKAGE = "COOLING_BLOCKAGE"
    PUMP_DEGRADATION = "PUMP_DEGRADATION"
    BEARING_WEAR = "BEARING_WEAR"
    OVERLOAD_CONDITION = "OVERLOAD_CONDITION"


@dataclass(frozen=True)
class ScenarioSpec:
    """Sampling distribution of the exogenous context for one scenario.

    Each ``Range`` is a closed interval sampled uniformly per episode. Fault
    onsets are expressed in recorded timesteps.
    """

    name: ScenarioName
    description: str
    ambient_mean_c: Range = (22.0, 30.0)
    ambient_amplitude_c: Range = (2.0, 5.0)
    load_base: Range = (0.55, 0.75)
    load_step_sd: float = 0.06
    initial_pump_efficiency: Range = (0.90, 0.97)
    initial_blockage: Range = (0.02, 0.08)
    initial_wear: Range = (0.02, 0.10)
    blockage_onset: Range = (0.0, 0.0)
    blockage_rate: Range = (0.0, 0.0)
    pump_onset: Range = (0.0, 0.0)
    pump_rate: Range = (0.0, 0.0)
    wear_onset: Range = (0.0, 0.0)
    wear_rate: Range = (0.0, 0.0)
    overload_onset: Range = (0.0, 0.0)
    overload_ramp_steps: Range = (0.0, 0.0)
    overload_peak: Range = (0.0, 0.0)  # 0 disables the overload ramp


SCENARIOS: dict[ScenarioName, ScenarioSpec] = {
    ScenarioName.NORMAL_OPERATION: ScenarioSpec(
        name=ScenarioName.NORMAL_OPERATION,
        description="Healthy plant: clean exchanger, healthy pump and bearing, nominal load schedule.",
    ),
    ScenarioName.COOLING_BLOCKAGE: ScenarioSpec(
        name=ScenarioName.COOLING_BLOCKAGE,
        description="Progressive fouling of the heat exchanger starting at a random onset; "
        "blockage grows self-acceleratingly to roughly 0.7-0.9 by the end of the episode.",
        blockage_onset=(60.0, 180.0),
        blockage_rate=(8.0e-4, 1.2e-3),
    ),
    ScenarioName.PUMP_DEGRADATION: ScenarioSpec(
        name=ScenarioName.PUMP_DEGRADATION,
        description="Coolant pump impeller/seal degradation: pump efficiency declines roughly "
        "linearly after a random onset to about 0.25-0.45.",
        pump_onset=(60.0, 180.0),
        pump_rate=(9.0e-4, 1.25e-3),
    ),
    ScenarioName.BEARING_WEAR: ScenarioSpec(
        name=ScenarioName.BEARING_WEAR,
        description="Drive-end bearing already partly worn; wear accelerates during the episode "
        "towards end of life.",
        initial_wear=(0.20, 0.30),
        wear_onset=(0.0, 60.0),
        wear_rate=(3.5e-4, 5.5e-4),
    ),
    ScenarioName.OVERLOAD_CONDITION: ScenarioSpec(
        name=ScenarioName.OVERLOAD_CONDITION,
        description="Production demand ramps the compressor above nameplate (1.10-1.25x rated) "
        "after a random onset; equipment health is nominal.",
        load_base=(0.65, 0.75),
        overload_onset=(120.0, 240.0),
        overload_ramp_steps=(60.0, 120.0),
        overload_peak=(1.10, 1.25),
    ),
}


def get_scenario(name: ScenarioName | str) -> ScenarioSpec:
    """Return the scenario specification for ``name`` (enum member or its string value)."""
    try:
        key = ScenarioName(name)
    except ValueError as exc:
        valid = ", ".join(s.value for s in ScenarioName)
        raise ValueError(f"Unknown scenario '{name}'. Valid scenarios: {valid}") from exc
    return SCENARIOS[key]


def _uniform(rng: np.random.Generator, bounds: Range) -> float:
    low, high = bounds
    if high < low:
        raise ValueError(f"invalid range {bounds}")
    return float(low) if high == low else float(rng.uniform(low, high))


def sample_episode_context(
    scenario: ScenarioName | str,
    rng: np.random.Generator,
    n_steps: int,
    params: SimulationParameters,
) -> EpisodeContext:
    """Sample the exogenous context of one episode of ``scenario``.

    Random draws are made in a fixed order so a given generator state always
    produces the same context.
    """
    if n_steps < 1:
        raise ValueError("n_steps must be >= 1")
    spec = get_scenario(scenario)
    warmup = params.warmup_steps
    n_total = warmup + n_steps

    ambient_mean = _uniform(rng, spec.ambient_mean_c)
    ambient_amp = _uniform(rng, spec.ambient_amplitude_c)
    ambient_phase = float(rng.uniform(0.0, 1440.0))
    load_base = _uniform(rng, spec.load_base)
    eta0 = _uniform(rng, spec.initial_pump_efficiency)
    blockage0 = _uniform(rng, spec.initial_blockage)
    wear0 = _uniform(rng, spec.initial_wear)
    blockage_onset = int(round(_uniform(rng, spec.blockage_onset)))
    blockage_rate = _uniform(rng, spec.blockage_rate)
    pump_onset = int(round(_uniform(rng, spec.pump_onset)))
    pump_rate = _uniform(rng, spec.pump_rate)
    wear_onset = int(round(_uniform(rng, spec.wear_onset)))
    wear_rate = _uniform(rng, spec.wear_rate)
    overload_onset = int(round(_uniform(rng, spec.overload_onset)))
    overload_ramp = int(round(_uniform(rng, spec.overload_ramp_steps)))
    overload_peak = _uniform(rng, spec.overload_peak)

    ambient_target = diurnal_profile(n_total, ambient_mean, ambient_amp, ambient_phase)
    load_setpoint = piecewise_setpoint(
        rng, n_total, base=load_base, step_sd=spec.load_step_sd,
        min_dwell=90, max_dwell=240, low=0.3, high=0.95,
    )
    if overload_peak > 0.0:
        # Additive ramp raising the production schedule towards the overload peak.
        load_setpoint = load_setpoint + ramp(
            n_total, warmup + overload_onset, overload_ramp, 0.0, overload_peak - load_base
        )
        load_setpoint = np.clip(load_setpoint, params.load_min, params.load_max)

    schedules = {
        "ambient_target": ambient_target,
        "load_setpoint": load_setpoint,
        "blockage_growth_rate": onset_rate(n_total, warmup + blockage_onset, blockage_rate),
        "pump_degradation_rate": onset_rate(n_total, warmup + pump_onset, pump_rate),
        "wear_rate": onset_rate(n_total, warmup + wear_onset, wear_rate),
    }

    inlet0 = params.inlet_base_c + params.inlet_ambient_gain * float(ambient_target[0])
    initial_state = {
        "ambient_temperature": float(ambient_target[0]),
        "operating_load": float(load_setpoint[0]),
        "coolant_command": params.coolant_base,
        "pump_efficiency": eta0,
        "blockage_index": blockage0,
        "bearing_wear": wear0,
        "inlet_temperature": inlet0,
        "outlet_temperature": inlet0 + 9.0,
        "bearing_temperature": inlet0 + 20.0,
    }
    sampled = {
        "ambient_mean_c": ambient_mean,
        "ambient_amplitude_c": ambient_amp,
        "ambient_phase_steps": ambient_phase,
        "load_base": load_base,
        "initial_pump_efficiency": eta0,
        "initial_blockage": blockage0,
        "initial_wear": wear0,
        "blockage_onset_step": float(blockage_onset),
        "blockage_rate": blockage_rate,
        "pump_onset_step": float(pump_onset),
        "pump_rate": pump_rate,
        "wear_onset_step": float(wear_onset),
        "wear_rate": wear_rate,
        "overload_onset_step": float(overload_onset),
        "overload_ramp_steps": float(overload_ramp),
        "overload_peak": overload_peak,
    }
    return EpisodeContext(
        scenario=spec.name.value,
        n_steps=n_steps,
        warmup_steps=warmup,
        schedules=schedules,
        initial_state=initial_state,
        sampled_parameters=sampled,
    )
