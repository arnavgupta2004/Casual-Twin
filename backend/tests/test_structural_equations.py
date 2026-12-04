"""Structural-equation consistency and local (mechanism-level) monotonicity."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from causaltwin.simulator.dynamics import EpisodeBatch, structural_noise_key
from causaltwin.simulator.graph import (
    contemporaneous_is_acyclic,
    descendants,
    ground_truth_document,
    summary_graph_edges,
)
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS as P
from causaltwin.simulator.scenarios import ScenarioName
from causaltwin.simulator.structural_equations import (
    MECHANISM_INDEX,
    MECHANISMS,
    NoiseKind,
    StepInputs,
    UndeclaredParentError,
    per_step_hazard,
    risk_logit,
)
from causaltwin.simulator.variables import VARIABLE_NAMES

REPO_ROOT = Path(__file__).resolve().parents[2]


def _call(name: str, cur=None, lag=None, ctx=None, noise=0.0) -> np.ndarray:
    """Evaluate one mechanism on hand-built inputs (arrays broadcast over a grid)."""
    mech = MECHANISM_INDEX[name]
    to_arr = lambda d: {k: np.atleast_1d(np.asarray(v, dtype=float)) for k, v in (d or {}).items()}  # noqa: E731
    current, lagged, context = to_arr(cur), to_arr(lag), to_arr(ctx)
    size = max([len(v) for v in (*current.values(), *lagged.values(), *context.values())] or [1])
    u = None if mech.noise is NoiseKind.NONE else np.full(size, noise)
    return mech.equation(StepInputs(mech, current, lagged, context, u, P))


# --------------------------------------------------------------------------- graph


def test_every_variable_has_exactly_one_mechanism() -> None:
    names = [m.name for m in MECHANISMS]
    assert len(names) == len(set(names)) and set(names) == set(VARIABLE_NAMES)


def test_contemporaneous_graph_is_acyclic_and_registry_is_topological() -> None:
    assert contemporaneous_is_acyclic()
    seen: set[str] = set()
    for mech in MECHANISMS:
        assert set(mech.parents) <= seen, mech.name
        seen.add(mech.name)


def test_failure_event_is_not_a_parent_of_anything() -> None:
    assert all(source != "failure_event" for source, _ in summary_graph_edges())
    assert "failure_event" not in MECHANISM_INDEX["failure_risk"].parents


def test_specified_causal_pathways_exist() -> None:
    edges = set(summary_graph_edges())
    for edge in [
        ("operating_load", "motor_current"), ("motor_current", "heat_generation"),
        ("heat_generation", "outlet_temperature"), ("outlet_temperature", "failure_risk"),
        ("ambient_temperature", "inlet_temperature"), ("inlet_temperature", "outlet_temperature"),
        ("coolant_command", "effective_coolant_flow"), ("effective_coolant_flow", "outlet_temperature"),
        ("pump_efficiency", "effective_coolant_flow"), ("blockage_index", "effective_coolant_flow"),
        ("effective_coolant_flow", "coolant_pressure"), ("bearing_wear", "vibration"),
        ("vibration", "failure_risk"), ("bearing_wear", "bearing_temperature"),
        ("bearing_temperature", "failure_risk"), ("operating_load", "vibration"),
    ]:
        assert edge in edges, edge
    # Blockage reaches pressure only through flow (no direct edge).
    assert ("blockage_index", "coolant_pressure") not in edges
    assert "coolant_pressure" in descendants("blockage_index")


def test_ground_truth_file_matches_registry() -> None:
    path = REPO_ROOT / "data" / "metadata" / "ground_truth_dag.json"
    assert path.exists(), "run scripts/generate_dataset.py to export the ground-truth DAG"
    on_disk = json.loads(path.read_text())
    assert on_disk == json.loads(json.dumps(ground_truth_document()))


# --------------------------------------------------------------------------- declared parents


def test_mechanisms_read_exactly_their_declared_inputs(twin, batches) -> None:
    result = twin.simulate(batches[ScenarioName.BEARING_WEAR], record_access=True)
    assert result.access_log is not None
    for mech in MECHANISMS:
        declared = (
            {("cur", p) for p in mech.parents}
            | {("lag", p) for p in mech.lagged_parents}
            | {("ctx", k) for k in mech.context_inputs}
        )
        assert result.access_log[mech.name] == declared, mech.name


def test_reading_an_undeclared_parent_raises() -> None:
    mech = MECHANISM_INDEX["effective_coolant_flow"]
    inputs = StepInputs(mech, {"outlet_temperature": np.zeros(1)}, {}, {}, np.zeros(1), P)
    with pytest.raises(UndeclaredParentError):
        inputs.cur("outlet_temperature")


# --------------------------------------------------------------------------- consistency


@pytest.mark.parametrize("scenario", list(ScenarioName))
def test_recorded_trajectories_satisfy_structural_equations(twin, batches, scenario) -> None:
    """Recompute every mechanism from recorded parents and recorded noise."""
    batch: EpisodeBatch = batches[scenario]
    result = twin.simulate(batch)
    latent, w = result.latent, batch.warmup_steps
    rng = np.random.default_rng(0)
    for t in rng.choice(np.arange(1, batch.n_steps), size=25, replace=False):
        current = {name: latent[name][t] for name in VARIABLE_NAMES}
        lagged = {name: latent[name][t - 1] for name in VARIABLE_NAMES}
        context = {k: v[w + t] for k, v in batch.schedules.items()}
        for mech in MECHANISMS:
            noise = None if mech.noise is NoiseKind.NONE else batch.noise[structural_noise_key(mech.name)][w + t]
            recomputed = mech.equation(StepInputs(mech, current, lagged, context, noise, P))
            np.testing.assert_allclose(recomputed, current[mech.name], rtol=0, atol=1e-12, err_msg=mech.name)


# --------------------------------------------------------------------------- local monotonicity


def test_flow_increases_with_command_and_efficiency_and_decreases_with_blockage() -> None:
    grid = np.linspace(0.1, 1.0, 10)
    flow_u = _call("effective_coolant_flow", cur={"coolant_command": grid, "pump_efficiency": 0.9, "blockage_index": 0.1})
    flow_e = _call("effective_coolant_flow", cur={"coolant_command": 0.7, "pump_efficiency": grid, "blockage_index": 0.1})
    flow_b = _call("effective_coolant_flow", cur={"coolant_command": 0.7, "pump_efficiency": 0.9, "blockage_index": grid * 0.9})
    assert np.all(np.diff(flow_u) > 0) and np.all(np.diff(flow_e) > 0) and np.all(np.diff(flow_b) < 0)


def test_pressure_rises_as_blockage_restricts_flow_and_falls_with_pump_degradation() -> None:
    blockage = np.linspace(0.0, 0.9, 10)
    flow = _call("effective_coolant_flow", cur={"coolant_command": 0.8, "pump_efficiency": 0.9, "blockage_index": blockage})
    pressure = _call("coolant_pressure", cur={"coolant_command": 0.8, "pump_efficiency": 0.9, "effective_coolant_flow": flow})
    assert np.all(np.diff(pressure) > 0)
    eta = np.linspace(0.3, 1.0, 8)
    flow_eta = _call("effective_coolant_flow", cur={"coolant_command": 0.8, "pump_efficiency": eta, "blockage_index": 0.05})
    pressure_eta = _call("coolant_pressure", cur={"coolant_command": 0.8, "pump_efficiency": eta, "effective_coolant_flow": flow_eta})
    assert np.all(np.diff(pressure_eta) > 0)


def test_outlet_temperature_tracks_energy_balance() -> None:
    heat = np.linspace(10, 60, 6)
    t_heat = _call("outlet_temperature", cur={"inlet_temperature": 25, "heat_generation": heat, "effective_coolant_flow": 30}, lag={"outlet_temperature": 35})
    flow = np.linspace(5, 70, 6)
    t_flow = _call("outlet_temperature", cur={"inlet_temperature": 25, "heat_generation": 30, "effective_coolant_flow": flow}, lag={"outlet_temperature": 35})
    assert np.all(np.diff(t_heat) > 0) and np.all(np.diff(t_flow) < 0)
    # Fixed point: at steady state the temperature does not move (noise = 0).
    steady = 25 + 30 / (P.coolant_heat_capacity_kw_per_lpm_k * (30 + P.passive_flow_equiv_lpm))
    same = _call("outlet_temperature", cur={"inlet_temperature": 25, "heat_generation": 30, "effective_coolant_flow": 30}, lag={"outlet_temperature": steady})
    np.testing.assert_allclose(same, steady, atol=1e-12)


def test_mechanical_responses_increase_with_wear_and_load() -> None:
    grid = np.linspace(0.0, 1.0, 11)
    load_grid = np.linspace(0.2, 1.3, 11)
    assert np.all(np.diff(_call("vibration", cur={"operating_load": 0.7, "bearing_wear": grid})) > 0)
    assert np.all(np.diff(_call("vibration", cur={"operating_load": load_grid, "bearing_wear": 0.2})) > 0)
    assert np.all(np.diff(_call("motor_current", cur={"operating_load": load_grid, "bearing_wear": 0.2})) > 0)
    assert np.all(np.diff(_call("motor_current", cur={"operating_load": 0.7, "bearing_wear": grid})) > 0)
    tb = _call("bearing_temperature", cur={"outlet_temperature": 35, "bearing_wear": grid[1:], "operating_load": 0.7}, lag={"bearing_temperature": 50})
    assert np.all(np.diff(tb) > 0)


def test_risk_logit_is_monotone_in_every_stressor() -> None:
    base = dict(outlet_temperature=40.0, bearing_temperature=60.0, vibration=2.5, motor_current=80.0,
                effective_coolant_flow=35.0, coolant_pressure=1.8)
    increasing = {"outlet_temperature": (20, 90), "bearing_temperature": (30, 120), "vibration": (0.5, 15),
                  "motor_current": (40, 150), "coolant_pressure": (0.5, 5.0)}
    decreasing = {"effective_coolant_flow": (0, 75)}
    for name, (lo, hi) in {**increasing, **decreasing}.items():
        values = np.linspace(lo, hi, 50)
        args = {k: np.full(50, v) for k, v in base.items()}
        args[name] = values
        z = risk_logit(**args, p=P)
        diffs = np.diff(z)
        assert np.all(diffs > 0) if name in increasing else np.all(diffs < 0), name


def test_healthy_operating_point_has_low_risk() -> None:
    risk = _call("failure_risk", cur=dict(outlet_temperature=35, bearing_temperature=48, vibration=1.9,
                                          motor_current=66, effective_coolant_flow=35, coolant_pressure=1.5))
    assert 0.005 < risk[0] < 0.02


def test_hazard_conversion_is_consistent_with_horizon_probability() -> None:
    risk = np.array([0.0, 0.01, 0.2, 0.5, 0.99])
    h = per_step_hazard(risk, P.risk_horizon_steps)
    np.testing.assert_allclose(1 - (1 - h) ** P.risk_horizon_steps, risk, atol=1e-10)
    assert np.all((h >= 0) & (h <= 1))
