"""Variable catalogue for the compressor cooling-loop digital twin.

Every variable produced by the structural causal model is declared here with
its physical meaning, unit, admissible range and observation characteristics.
This catalogue is the single place where units and ranges are defined; the
structural equations, data validation and API schemas all read from it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class VariableRole(str, Enum):
    """Coarse role of a variable inside the plant."""

    ENVIRONMENT = "environment"
    CONTROL = "control"
    HEALTH_STATE = "health_state"
    PROCESS = "process"
    OUTCOME = "outcome"


@dataclass(frozen=True)
class VariableSpec:
    """Static description of one variable of the digital twin.

    Attributes:
        name: Column name used everywhere (telemetry, graph, API).
        unit: Physical unit, or ``"fraction"`` / ``"probability"`` / ``"binary"``.
        description: Plain-language meaning of the variable.
        role: Coarse plant role.
        subsystem: Plant subsystem the variable belongs to.
        valid_min: Lower physical bound. Latent and observed values must respect it.
        valid_max: Upper physical bound.
        sensor_noise_sd: Standard deviation of additive Gaussian measurement noise
            applied to the observed telemetry (0 means the value is recorded exactly).
        intervenable: Whether a hard ``do()`` intervention on this variable is allowed.
        actionable: Whether an operator could plausibly set this variable in the real
            plant (used by later phases to restrict recommended interventions).
    """

    name: str
    unit: str
    description: str
    role: VariableRole
    subsystem: str
    valid_min: float
    valid_max: float
    sensor_noise_sd: float
    intervenable: bool
    actionable: bool


VARIABLES: tuple[VariableSpec, ...] = (
    VariableSpec(
        "ambient_temperature", "degC",
        "Air temperature around the compressor skid; drives the chiller supply temperature.",
        VariableRole.ENVIRONMENT, "environment", -10.0, 55.0, 0.2, True, False,
    ),
    VariableSpec(
        "operating_load", "fraction of rated",
        "Compressor duty as a fraction of rated throughput (1.0 = nameplate).",
        VariableRole.CONTROL, "environment", 0.0, 1.5, 0.005, True, True,
    ),
    VariableSpec(
        "coolant_command", "fraction",
        "Coolant pump speed command issued by the cooling controller (0 = off, 1 = max).",
        VariableRole.CONTROL, "cooling", 0.0, 1.0, 0.0, True, True,
    ),
    VariableSpec(
        "pump_efficiency", "fraction",
        "Hydraulic efficiency of the coolant pump relative to a new pump (1.0 = as new).",
        VariableRole.HEALTH_STATE, "cooling", 0.0, 1.0, 0.01, True, True,
    ),
    VariableSpec(
        "blockage_index", "fraction",
        "Fraction of heat-exchanger flow area lost to fouling (0 = clean, 1 = fully blocked).",
        VariableRole.HEALTH_STATE, "cooling", 0.0, 1.0, 0.01, True, True,
    ),
    VariableSpec(
        "bearing_wear", "fraction",
        "Normalised bearing degradation index (0 = new, 1 = end of life).",
        VariableRole.HEALTH_STATE, "mechanical", 0.0, 1.0, 0.01, True, True,
    ),
    VariableSpec(
        "inlet_temperature", "degC",
        "Coolant supply temperature entering the compressor jacket.",
        VariableRole.PROCESS, "cooling", -5.0, 60.0, 0.2, True, False,
    ),
    VariableSpec(
        "motor_current", "A",
        "RMS drive-motor current; rated current is 100 A.",
        VariableRole.PROCESS, "mechanical", 0.0, 200.0, 1.0, True, False,
    ),
    VariableSpec(
        "heat_generation", "kW",
        "Heat released into the compressor body (motor copper losses + compression heat). "
        "In a real plant this is a soft-sensor estimate.",
        VariableRole.PROCESS, "thermal", 0.0, 150.0, 0.5, True, False,
    ),
    VariableSpec(
        "effective_coolant_flow", "L/min",
        "Coolant volumetric flow actually delivered through the heat exchanger.",
        VariableRole.PROCESS, "cooling", 0.0, 100.0, 0.5, True, False,
    ),
    VariableSpec(
        "coolant_pressure", "bar",
        "Coolant pump discharge pressure (gauge).",
        VariableRole.PROCESS, "cooling", 0.0, 6.0, 0.02, True, False,
    ),
    VariableSpec(
        "outlet_temperature", "degC",
        "Coolant temperature leaving the compressor jacket; proxy for the machine thermal state.",
        VariableRole.PROCESS, "thermal", -5.0, 150.0, 0.2, True, False,
    ),
    VariableSpec(
        "vibration", "mm/s",
        "Broadband RMS vibration velocity at the drive-end bearing housing.",
        VariableRole.PROCESS, "mechanical", 0.0, 40.0, 0.1, True, False,
    ),
    VariableSpec(
        "bearing_temperature", "degC",
        "Drive-end bearing temperature.",
        VariableRole.PROCESS, "mechanical", -5.0, 200.0, 0.3, True, False,
    ),
    VariableSpec(
        "failure_risk", "probability",
        "Simulator probability that the compressor trips/fails within the next "
        "risk horizon (60 timesteps = 60 minutes).",
        VariableRole.OUTCOME, "outcome", 0.0, 1.0, 0.0, False, False,
    ),
    VariableSpec(
        "failure_event", "binary",
        "Realised failure/trip indicator at this timestep, sampled from the per-step hazard "
        "implied by failure_risk.",
        VariableRole.OUTCOME, "outcome", 0.0, 1.0, 0.0, False, False,
    ),
)

VARIABLE_INDEX: dict[str, VariableSpec] = {v.name: v for v in VARIABLES}
VARIABLE_NAMES: tuple[str, ...] = tuple(v.name for v in VARIABLES)
INTERVENABLE_VARIABLES: tuple[str, ...] = tuple(v.name for v in VARIABLES if v.intervenable)
ACTIONABLE_VARIABLES: tuple[str, ...] = tuple(v.name for v in VARIABLES if v.actionable)


def get_variable(name: str) -> VariableSpec:
    """Return the specification for ``name``.

    Raises:
        KeyError: if the variable does not exist, with the list of valid names.
    """
    try:
        return VARIABLE_INDEX[name]
    except KeyError as exc:
        raise KeyError(
            f"Unknown variable '{name}'. Valid variables: {', '.join(VARIABLE_NAMES)}"
        ) from exc
