"""Structural equations of the compressor cooling-loop causal model.

Each endogenous variable ``X`` has exactly one mechanism

    X_t = f_X( Pa_contemp(X)_t , Pa_lagged(X)_{t-1} , C_X(t) , U_X,t ; theta )

where ``Pa_contemp`` are parents evaluated at the same timestep, ``Pa_lagged``
are parents evaluated at the previous timestep, ``C_X(t)`` is an exogenous,
pre-sampled episode schedule (e.g. a production setpoint or a degradation
rate) and ``U_X,t`` is the variable's exogenous noise.

The registry ``MECHANISMS`` is listed in a topological order of the
contemporaneous graph, so a single forward pass per timestep evaluates the
model. Mechanisms can only read the inputs they declare: ``StepInputs``
raises ``UndeclaredParentError`` otherwise, which keeps the declared ground
truth graph and the executed equations identical by construction.

All functions operate on numpy arrays of shape ``(n_episodes,)`` so that many
episodes are simulated in lockstep.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import NDArray
from scipy.special import expit

from causaltwin.simulator.parameters import SimulationParameters

FloatArray = NDArray[np.float64]


class NoiseKind(str, Enum):
    """Distribution of a mechanism's exogenous noise term."""

    NONE = "none"
    NORMAL = "standard_normal"
    UNIFORM = "uniform_0_1"


class UndeclaredParentError(KeyError):
    """Raised when a mechanism reads an input it did not declare."""


class StepInputs:
    """Read-only view of the inputs available to one mechanism at one timestep."""

    __slots__ = ("_mechanism", "_current", "_lagged", "_context", "noise", "params", "accessed")

    def __init__(
        self,
        mechanism: Mechanism,
        current: Mapping[str, FloatArray],
        lagged: Mapping[str, FloatArray],
        context: Mapping[str, FloatArray],
        noise: FloatArray | None,
        params: SimulationParameters,
        record_access: bool = False,
    ) -> None:
        self._mechanism = mechanism
        self._current = current
        self._lagged = lagged
        self._context = context
        self.noise = noise
        self.params = params
        self.accessed: set[tuple[str, str]] | None = set() if record_access else None

    def cur(self, name: str) -> FloatArray:
        """Value of contemporaneous parent ``name`` at the current timestep."""
        if name not in self._mechanism.parents:
            raise UndeclaredParentError(
                f"{self._mechanism.name} read undeclared contemporaneous parent '{name}'"
            )
        if self.accessed is not None:
            self.accessed.add(("cur", name))
        return self._current[name]

    def lag(self, name: str) -> FloatArray:
        """Value of lagged parent ``name`` at the previous timestep."""
        if name not in self._mechanism.lagged_parents:
            raise UndeclaredParentError(
                f"{self._mechanism.name} read undeclared lagged parent '{name}'"
            )
        if self.accessed is not None:
            self.accessed.add(("lag", name))
        return self._lagged[name]

    def ctx(self, key: str) -> FloatArray:
        """Value of exogenous episode schedule ``key`` at the current timestep."""
        if key not in self._mechanism.context_inputs:
            raise UndeclaredParentError(
                f"{self._mechanism.name} read undeclared context input '{key}'"
            )
        if self.accessed is not None:
            self.accessed.add(("ctx", key))
        return self._context[key]

    @property
    def u(self) -> FloatArray:
        """Exogenous noise of this mechanism (raises if it declares none)."""
        if self.noise is None:
            raise UndeclaredParentError(f"{self._mechanism.name} declares no exogenous noise")
        return self.noise


@dataclass(frozen=True)
class Mechanism:
    """One structural equation of the SCM."""

    name: str
    parents: tuple[str, ...]
    lagged_parents: tuple[str, ...]
    context_inputs: tuple[str, ...]
    noise: NoiseKind
    equation: Callable[[StepInputs], FloatArray]
    formula: str


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def softplus(x: FloatArray) -> FloatArray:
    """Numerically stable ``log(1 + exp(x))``: a smooth hinge used for exceedances."""
    return np.logaddexp(0.0, x)


def sigmoid(x: FloatArray) -> FloatArray:
    """Numerically stable logistic function."""
    return np.asarray(expit(x), dtype=np.float64)


def per_step_hazard(risk: FloatArray, horizon_steps: int) -> FloatArray:
    """Convert a horizon probability into a constant per-step hazard.

    If ``risk`` is P(failure within ``H`` steps) under a constant hazard ``h``,
    then ``risk = 1 - (1 - h)^H`` and ``h = 1 - (1 - risk)^(1/H)``.
    """
    clipped = np.clip(risk, 0.0, 1.0 - 1e-12)
    return 1.0 - np.power(1.0 - clipped, 1.0 / horizon_steps)


def risk_logit(
    outlet_temperature: FloatArray,
    bearing_temperature: FloatArray,
    vibration: FloatArray,
    motor_current: FloatArray,
    effective_coolant_flow: FloatArray,
    coolant_pressure: FloatArray,
    p: SimulationParameters,
) -> FloatArray:
    """Linear predictor of the failure-risk logistic model.

    Each physical stressor enters through a softplus exceedance over an
    engineering alarm threshold, so a variable contributes almost nothing in
    its healthy range and roughly linearly (on the logit scale) beyond it.
    Every term is monotone non-decreasing in the stress direction.
    """
    return (
        p.risk_intercept
        + p.risk_outlet_weight * softplus((outlet_temperature - p.risk_outlet_ref_c) / p.risk_outlet_scale_c)
        + p.risk_bearing_weight * softplus((bearing_temperature - p.risk_bearing_ref_c) / p.risk_bearing_scale_c)
        + p.risk_vibration_weight * softplus((vibration - p.risk_vibration_ref) / p.risk_vibration_scale)
        + p.risk_current_weight * softplus((motor_current - p.risk_current_ref_a) / p.risk_current_scale_a)
        + p.risk_flow_weight * softplus((p.risk_flow_ref_lpm - effective_coolant_flow) / p.risk_flow_scale_lpm)
        + p.risk_pressure_weight * softplus((coolant_pressure - p.risk_pressure_ref_bar) / p.risk_pressure_scale_bar)
    )


# ---------------------------------------------------------------------------
# mechanisms (topological order within a timestep)
# ---------------------------------------------------------------------------


def _ambient_temperature(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("ambient_temperature")
    return prev + p.ambient_reversion * (s.ctx("ambient_target") - prev) + p.ambient_noise_sd * s.u


def _operating_load(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("operating_load")
    value = prev + p.load_reversion * (s.ctx("load_setpoint") - prev) + p.load_noise_sd * s.u
    return np.clip(value, p.load_min, p.load_max)


def _pump_efficiency(s: StepInputs) -> FloatArray:
    p = s.params
    value = s.lag("pump_efficiency") - s.ctx("pump_degradation_rate") + p.pump_noise_sd * s.u
    return np.clip(value, p.pump_min, p.pump_max)


def _blockage_index(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("blockage_index")
    growth = s.ctx("blockage_growth_rate") * (1.0 + p.blockage_feedback * prev)
    return np.clip(prev + growth + p.blockage_noise_sd * s.u, 0.0, p.blockage_max)


def _bearing_wear(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("bearing_wear")
    load_prev = s.lag("operating_load")
    increment = (
        s.ctx("wear_rate") * (1.0 + p.wear_feedback * prev)
        + p.wear_load_coeff * load_prev**2
        + p.wear_noise_scale * np.abs(s.u)
    )
    return np.clip(prev + increment, 0.0, 1.0)


def _coolant_command(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("coolant_command")
    t_out_prev = s.lag("outlet_temperature")
    target = np.clip(
        p.coolant_base + p.coolant_gain_per_c * (t_out_prev - p.coolant_setpoint_c),
        p.coolant_auto_min,
        p.coolant_auto_max,
    )
    value = prev + p.coolant_slew * (target - prev) + p.coolant_noise_sd * s.u
    # Output limiter: automatic control never leaves its authority band (manual do() may).
    return np.clip(value, p.coolant_auto_min, p.coolant_auto_max)


def _inlet_temperature(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("inlet_temperature")
    target = p.inlet_base_c + p.inlet_ambient_gain * s.cur("ambient_temperature")
    return prev + p.inlet_reversion * (target - prev) + p.inlet_noise_sd * s.u


def _motor_current(s: StepInputs) -> FloatArray:
    p = s.params
    load = s.cur("operating_load")
    wear = s.cur("bearing_wear")
    value = (
        p.current_no_load_a
        + p.current_load_coeff_a * np.power(load, p.current_load_exponent) * (1.0 + p.current_wear_coeff * wear)
        + p.current_noise_sd * s.u
    )
    return np.maximum(value, 0.0)


def _heat_generation(s: StepInputs) -> FloatArray:
    p = s.params
    current = s.cur("motor_current")
    load = s.cur("operating_load")
    value = (
        p.heat_copper_kw * (current / p.current_rated_a) ** 2
        + p.heat_compression_kw * load
        + p.heat_noise_sd * s.u
    )
    return np.maximum(value, 0.0)


def _effective_coolant_flow(s: StepInputs) -> FloatArray:
    p = s.params
    command = s.cur("coolant_command")
    efficiency = s.cur("pump_efficiency")
    blockage = s.cur("blockage_index")
    value = (
        p.flow_max_lpm * command * efficiency * np.power(1.0 - blockage, p.flow_blockage_exponent)
        + p.flow_noise_sd * s.u
    )
    return np.maximum(value, 0.0)


def _coolant_pressure(s: StepInputs) -> FloatArray:
    p = s.params
    drive = s.cur("coolant_command") * s.cur("pump_efficiency")
    flow_fraction = s.cur("effective_coolant_flow") / p.flow_max_lpm
    value = (
        p.pressure_static_bar
        + p.pressure_shutoff_head_bar * drive**2
        - p.pressure_flow_coeff_bar * flow_fraction**2
        + p.pressure_noise_sd * s.u
    )
    return np.maximum(value, 0.0)


def _outlet_temperature(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("outlet_temperature")
    flow = s.cur("effective_coolant_flow")
    steady_state = s.cur("inlet_temperature") + s.cur("heat_generation") / (
        p.coolant_heat_capacity_kw_per_lpm_k * (flow + p.passive_flow_equiv_lpm)
    )
    return prev + (steady_state - prev) / p.outlet_time_constant + p.outlet_noise_sd * s.u


def _vibration(s: StepInputs) -> FloatArray:
    p = s.params
    load = s.cur("operating_load")
    wear = s.cur("bearing_wear")
    deterministic = p.vib_base + p.vib_load_coeff * load**2 + p.vib_wear_coeff * wear**2
    return deterministic * np.exp(p.vib_noise_sd * s.u)


def _bearing_temperature(s: StepInputs) -> FloatArray:
    p = s.params
    prev = s.lag("bearing_temperature")
    wear = s.cur("bearing_wear")
    load = s.cur("operating_load")
    steady_state = (
        s.cur("outlet_temperature")
        + p.bearing_offset_c
        + p.bearing_wear_coeff_c * np.power(wear, p.bearing_wear_exponent) * (0.5 + load)
        + p.bearing_load_coeff_c * load
    )
    return prev + (steady_state - prev) / p.bearing_time_constant + p.bearing_noise_sd * s.u


def _failure_risk(s: StepInputs) -> FloatArray:
    return sigmoid(
        risk_logit(
            s.cur("outlet_temperature"),
            s.cur("bearing_temperature"),
            s.cur("vibration"),
            s.cur("motor_current"),
            s.cur("effective_coolant_flow"),
            s.cur("coolant_pressure"),
            s.params,
        )
    )


def _failure_event(s: StepInputs) -> FloatArray:
    hazard = per_step_hazard(s.cur("failure_risk"), s.params.risk_horizon_steps)
    return (s.u < hazard).astype(np.float64)


MECHANISMS: tuple[Mechanism, ...] = (
    Mechanism(
        "ambient_temperature", (), ("ambient_temperature",), ("ambient_target",), NoiseKind.NORMAL,
        _ambient_temperature,
        "A_t = A_{t-1} + k_A (m_A(t) - A_{t-1}) + s_A U",
    ),
    Mechanism(
        "operating_load", (), ("operating_load",), ("load_setpoint",), NoiseKind.NORMAL,
        _operating_load,
        "L_t = clip(L_{t-1} + k_L (s_L(t) - L_{t-1}) + s_L U, L_min, L_max)",
    ),
    Mechanism(
        "pump_efficiency", (), ("pump_efficiency",), ("pump_degradation_rate",), NoiseKind.NORMAL,
        _pump_efficiency,
        "eta_t = clip(eta_{t-1} - r_eta(t) + s_eta U, eta_min, 1)",
    ),
    Mechanism(
        "blockage_index", (), ("blockage_index",), ("blockage_growth_rate",), NoiseKind.NORMAL,
        _blockage_index,
        "B_t = clip(B_{t-1} + r_B(t)(1 + c_B B_{t-1}) + s_B U, 0, B_max)",
    ),
    Mechanism(
        "bearing_wear", (), ("bearing_wear", "operating_load"), ("wear_rate",), NoiseKind.NORMAL,
        _bearing_wear,
        "W_t = clip(W_{t-1} + r_W(t)(1 + c_W W_{t-1}) + k_WL L_{t-1}^2 + s_W |U|, 0, 1)",
    ),
    Mechanism(
        "coolant_command", (), ("coolant_command", "outlet_temperature"), (), NoiseKind.NORMAL,
        _coolant_command,
        "u_t = clip(u_{t-1} + g (clip(u_0 + K_p (T_out,{t-1} - T_set), u_lo, u_hi) - u_{t-1}) + s_u U, u_lo, u_hi)",
    ),
    Mechanism(
        "inlet_temperature", ("ambient_temperature",), ("inlet_temperature",), (), NoiseKind.NORMAL,
        _inlet_temperature,
        "T_in,t = T_in,{t-1} + k_in (a_0 + a_1 A_t - T_in,{t-1}) + s_in U",
    ),
    Mechanism(
        "motor_current", ("operating_load", "bearing_wear"), (), (), NoiseKind.NORMAL,
        _motor_current,
        "I_t = max(0, I_0 + I_L L_t^n (1 + c_I W_t) + s_I U)",
    ),
    Mechanism(
        "heat_generation", ("motor_current", "operating_load"), (), (), NoiseKind.NORMAL,
        _heat_generation,
        "H_t = max(0, q_cu (I_t / I_rated)^2 + q_c L_t + s_H U)",
    ),
    Mechanism(
        "effective_coolant_flow", ("coolant_command", "pump_efficiency", "blockage_index"), (), (),
        NoiseKind.NORMAL,
        _effective_coolant_flow,
        "Q_t = max(0, Q_max u_t eta_t (1 - B_t)^gamma + s_Q U)",
    ),
    Mechanism(
        "coolant_pressure", ("coolant_command", "pump_efficiency", "effective_coolant_flow"), (), (),
        NoiseKind.NORMAL,
        _coolant_pressure,
        "P_t = max(0, P_s + h_0 (u_t eta_t)^2 - h_1 (Q_t / Q_max)^2 + s_P U)",
    ),
    Mechanism(
        "outlet_temperature", ("inlet_temperature", "heat_generation", "effective_coolant_flow"),
        ("outlet_temperature",), (), NoiseKind.NORMAL,
        _outlet_temperature,
        "T_out,t = T_out,{t-1} + (T_in,t + H_t / (c_w (Q_t + Q_p)) - T_out,{t-1}) / tau_out + s_out U",
    ),
    Mechanism(
        "vibration", ("operating_load", "bearing_wear"), (), (), NoiseKind.NORMAL,
        _vibration,
        "V_t = (v_0 + v_L L_t^2 + v_W W_t^2) exp(s_V U)",
    ),
    Mechanism(
        "bearing_temperature", ("outlet_temperature", "bearing_wear", "operating_load"),
        ("bearing_temperature",), (), NoiseKind.NORMAL,
        _bearing_temperature,
        "T_b,t = T_b,{t-1} + (T_out,t + d_b + c_bW W_t^m (0.5 + L_t) + c_bL L_t - T_b,{t-1}) / tau_b + s_b U",
    ),
    Mechanism(
        "failure_risk",
        ("outlet_temperature", "bearing_temperature", "vibration", "motor_current",
         "effective_coolant_flow", "coolant_pressure"),
        (), (), NoiseKind.NONE,
        _failure_risk,
        "R_t = sigmoid(b_0 + sum_k w_k softplus(+/-(X_k,t - x_k) / s_k))",
    ),
    Mechanism(
        "failure_event", ("failure_risk",), (), (), NoiseKind.UNIFORM,
        _failure_event,
        "F_t = 1[U < 1 - (1 - R_t)^(1/H)]",
    ),
)

MECHANISM_INDEX: dict[str, Mechanism] = {m.name: m for m in MECHANISMS}

# Variables whose previous value is read by some mechanism: they need initial values.
LAGGED_VARIABLES: tuple[str, ...] = tuple(
    sorted({parent for m in MECHANISMS for parent in m.lagged_parents})
)
CONTEXT_KEYS: tuple[str, ...] = tuple(sorted({k for m in MECHANISMS for k in m.context_inputs}))


def _check_topological_order() -> None:
    seen: set[str] = set()
    for mechanism in MECHANISMS:
        missing = [p for p in mechanism.parents if p not in seen]
        if missing:
            raise RuntimeError(
                f"Mechanism order is not topological: {mechanism.name} needs {missing} first"
            )
        seen.add(mechanism.name)


_check_topological_order()
