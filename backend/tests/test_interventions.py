"""Semantics of the do-operator and paired intervention experiments."""

from __future__ import annotations

import numpy as np
import pytest

from causaltwin.simulator.do_operator import Intervention, InterventionError
from causaltwin.simulator.graph import descendants
from causaltwin.simulator.interventions import compare_interventions, simulate_intervention
from causaltwin.simulator.scenarios import ScenarioName
from causaltwin.simulator.variables import VARIABLE_NAMES

START = 360
N_EP = 12


# --------------------------------------------------------------------------- equation replacement


@pytest.mark.parametrize(
    ("variable", "value", "scenario"),
    [
        ("coolant_command", 0.9, ScenarioName.PUMP_DEGRADATION),
        ("operating_load", 0.65, ScenarioName.OVERLOAD_CONDITION),
        ("blockage_index", 0.03, ScenarioName.COOLING_BLOCKAGE),
        ("bearing_wear", 0.05, ScenarioName.BEARING_WEAR),
        ("ambient_temperature", 15.0, ScenarioName.NORMAL_OPERATION),
        ("effective_coolant_flow", 40.0, ScenarioName.COOLING_BLOCKAGE),
        ("outlet_temperature", 30.0, ScenarioName.NORMAL_OPERATION),
    ],
)
def test_do_replaces_equation_and_only_descendants_change(twin, batches, variable, value, scenario) -> None:
    batch = batches[scenario]
    iv = Intervention(variable, value, START, 600)
    base = twin.simulate(batch)
    intv = twin.simulate(batch, [iv])
    # 1. The intervened variable equals the constant exactly inside the window.
    np.testing.assert_array_equal(intv.latent[variable][START:600], value)
    # 2. Nothing changes before the intervention starts (same exogenous noise).
    for name in VARIABLE_NAMES:
        np.testing.assert_array_equal(intv.latent[name][:START], base.latent[name][:START], err_msg=name)
    # 3. Non-descendants are bit-for-bit identical over the whole episode.
    affected = descendants(variable) | {variable}
    for name in set(VARIABLE_NAMES) - affected:
        np.testing.assert_array_equal(intv.latent[name], base.latent[name], err_msg=name)
    # 4. The intervention did something downstream (not a no-op).
    assert not np.array_equal(intv.latent["failure_risk"], base.latent["failure_risk"])


def test_do_on_flow_severs_its_incoming_edges(twin, batches) -> None:
    """Under do(Q = q), blockage growth no longer reaches flow, pressure or temperature."""
    batch = batches[ScenarioName.COOLING_BLOCKAGE]
    result = twin.simulate(batch, [Intervention("effective_coolant_flow", 40.0, START)])
    base = twin.simulate(batch)
    # Blockage still grows (it is a parent, untouched by the intervention) ...
    np.testing.assert_array_equal(result.latent["blockage_index"], base.latent["blockage_index"])
    # ... but outlet temperature no longer rises with it.
    t_out = result.latent["outlet_temperature"][START + 60 :]
    assert t_out.mean() < base.latent["outlet_temperature"][START + 60 :].mean() - 10
    assert np.abs(t_out[-1] - t_out[0]).mean() < 3


def test_state_variable_resumes_its_dynamics_after_the_window(twin, batches) -> None:
    batch = batches[ScenarioName.COOLING_BLOCKAGE]
    base = twin.simulate(batch)
    result = twin.simulate(batch, [Intervention("blockage_index", 0.0, 300, 400)])
    after = result.latent["blockage_index"][400:]
    assert np.all(after[0] < 0.05)  # restarts from the cleaned state
    assert np.all(after[-1] > after[0])  # fouling keeps growing afterwards
    assert np.all(after[-1] < base.latent["blockage_index"][-1])  # but remains below the factual level


def test_load_intervention_propagates_through_mechanical_and_thermal_paths(twin, batches) -> None:
    batch = batches[ScenarioName.OVERLOAD_CONDITION]
    base = twin.simulate(batch)
    result = twin.simulate(batch, [Intervention("operating_load", 0.65, START)])
    window = slice(START + 30, None)
    for name in ("motor_current", "heat_generation", "vibration", "outlet_temperature", "bearing_temperature",
                 "failure_risk"):
        assert result.latent[name][window].mean() < base.latent[name][window].mean(), name
    # Lower thermal load lets the feedback controller back off the coolant pump.
    assert result.latent["coolant_command"][window].mean() < base.latent["coolant_command"][window].mean()
    # Wear accumulates more slowly at lower load (lagged load -> wear edge).
    assert np.all(result.latent["bearing_wear"][-1] < base.latent["bearing_wear"][-1])


def test_coolant_intervention_propagates_through_cooling_path(twin, batches) -> None:
    batch = batches[ScenarioName.PUMP_DEGRADATION]
    base = twin.simulate(batch)
    result = twin.simulate(batch, [Intervention("coolant_command", 1.0, START)])
    window = slice(START + 30, None)
    assert result.latent["effective_coolant_flow"][window].mean() > base.latent["effective_coolant_flow"][window].mean()
    assert result.latent["outlet_temperature"][window].mean() < base.latent["outlet_temperature"][window].mean()
    assert result.latent["bearing_temperature"][window].mean() < base.latent["bearing_temperature"][window].mean()
    for name in ("motor_current", "vibration", "heat_generation", "bearing_wear", "operating_load"):
        np.testing.assert_array_equal(result.latent[name], base.latent[name], err_msg=name)


# --------------------------------------------------------------------------- dose-response


def _dose_response(twin, batch, variable, doses, fixed=()):
    means = {}
    for dose in doses:
        res = twin.simulate(batch, [*fixed, Intervention(variable, dose, 0)])
        means[dose] = {name: res.latent[name][60:].mean() for name in VARIABLE_NAMES}
    return means


def test_risk_increases_with_load_beyond_nominal(twin, batches) -> None:
    fixed = (Intervention("coolant_command", 0.7, 0),)
    doses = [0.8, 0.95, 1.1, 1.25, 1.4]
    means = _dose_response(twin, batches[ScenarioName.NORMAL_OPERATION], "operating_load", doses, fixed)
    for name in ("failure_risk", "motor_current", "outlet_temperature", "vibration"):
        series = [means[d][name] for d in doses]
        assert np.all(np.diff(series) > 0), name


def test_blockage_dose_response(twin, batches) -> None:
    fixed = (Intervention("coolant_command", 0.7, 0),)
    doses = [0.0, 0.3, 0.5, 0.7, 0.85]
    means = _dose_response(twin, batches[ScenarioName.NORMAL_OPERATION], "blockage_index", doses, fixed)
    assert np.all(np.diff([means[d]["effective_coolant_flow"] for d in doses]) < 0)
    assert np.all(np.diff([means[d]["coolant_pressure"] for d in doses]) > 0)
    assert np.all(np.diff([means[d]["outlet_temperature"] for d in doses]) > 0)
    assert np.all(np.diff([means[d]["failure_risk"] for d in doses]) > 0)


def test_pump_efficiency_dose_response(twin, batches) -> None:
    fixed = (Intervention("coolant_command", 0.7, 0),)
    doses = [0.3, 0.45, 0.6, 0.8, 1.0]
    means = _dose_response(twin, batches[ScenarioName.NORMAL_OPERATION], "pump_efficiency", doses, fixed)
    assert np.all(np.diff([means[d]["effective_coolant_flow"] for d in doses]) > 0)
    assert np.all(np.diff([means[d]["outlet_temperature"] for d in doses]) < 0)
    assert np.all(np.diff([means[d]["failure_risk"] for d in doses]) < 0)


def test_bearing_wear_dose_response(twin, batches) -> None:
    doses = [0.0, 0.25, 0.5, 0.75, 1.0]
    means = _dose_response(twin, batches[ScenarioName.NORMAL_OPERATION], "bearing_wear", doses)
    for name in ("vibration", "bearing_temperature", "motor_current", "failure_risk"):
        assert np.all(np.diff([means[d][name] for d in doses]) > 0), name


def test_coolant_command_lowers_temperature_when_exchanger_is_clean(twin, batches) -> None:
    doses = [0.4, 0.5, 0.6, 0.7, 0.8]
    means = _dose_response(twin, batches[ScenarioName.NORMAL_OPERATION], "coolant_command", doses)
    assert np.all(np.diff([means[d]["outlet_temperature"] for d in doses]) < 0)


# --------------------------------------------------------------------------- paired comparisons


@pytest.mark.parametrize(
    ("scenario", "intervention"),
    [
        (ScenarioName.COOLING_BLOCKAGE, Intervention("blockage_index", 0.03, START)),
        (ScenarioName.PUMP_DEGRADATION, Intervention("pump_efficiency", 0.95, START)),
        (ScenarioName.PUMP_DEGRADATION, Intervention("coolant_command", 0.9, START)),
        (ScenarioName.BEARING_WEAR, Intervention("bearing_wear", 0.05, START)),
        (ScenarioName.OVERLOAD_CONDITION, Intervention("operating_load", 0.65, START)),
    ],
)
def test_corrective_interventions_reduce_risk(scenario, intervention) -> None:
    cmp = simulate_intervention(scenario, [intervention], n_episodes=N_EP, seed=21)
    assert cmp.absolute_risk_reduction > 0
    assert cmp.effect.ci95_low is not None and cmp.effect.ci95_low > 0
    assert cmp.relative_risk_reduction is not None and 0 < cmp.relative_risk_reduction <= 1
    assert cmp.baseline_risk == pytest.approx(cmp.intervened_risk + cmp.absolute_risk_reduction)


def test_pushing_coolant_against_a_blocked_exchanger_raises_risk() -> None:
    """Counter-intuitive but physical: more pump drive into a fouled exchanger over-pressurises the loop."""
    cmp = simulate_intervention(
        ScenarioName.COOLING_BLOCKAGE, [Intervention("coolant_command", 1.0, START)], n_episodes=N_EP, seed=21
    )
    changes = {c.variable: c for c in cmp.downstream_changes}
    assert changes["coolant_pressure"].mean_difference > 0.5
    assert cmp.effect.ci95_high is not None and cmp.effect.ci95_high < 0


def test_comparison_reports_downstream_changes_consistent_with_graph() -> None:
    cmp = simulate_intervention(
        ScenarioName.OVERLOAD_CONDITION, [Intervention("operating_load", 0.7, START)], n_episodes=4, seed=2
    )
    for change in cmp.downstream_changes:
        if change.changed:
            assert change.is_ground_truth_descendant, change.variable
    changed = {c.variable for c in cmp.downstream_changes if c.changed}
    assert {"motor_current", "vibration", "outlet_temperature", "failure_risk"} <= changed
    assert "ambient_temperature" not in changed and "blockage_index" not in changed
    assert len(cmp.per_episode) == 4
    assert cmp.evaluation_start == START and cmp.evaluation_end == 720
    assert cmp.baseline_frame().shape == cmp.intervened_frame().shape


def test_paired_comparison_is_reproducible() -> None:
    args = (ScenarioName.BEARING_WEAR, [Intervention("operating_load", 0.5, 200)])
    a = simulate_intervention(*args, n_episodes=3, seed=4)
    b = simulate_intervention(*args, n_episodes=3, seed=4)
    assert a.effect == b.effect


def test_compare_interventions_ranks_on_a_shared_baseline() -> None:
    ranking = compare_interventions(
        ScenarioName.OVERLOAD_CONDITION,
        {
            "reduce_load": [Intervention("operating_load", 0.65, START)],
            "more_cooling": [Intervention("coolant_command", 0.9, START)],
            "new_bearing": [Intervention("bearing_wear", 0.05, START)],
        },
        n_episodes=N_EP,
        seed=8,
    )
    table = ranking.table()
    assert table["baseline_risk"].nunique() == 1
    assert list(table["absolute_risk_reduction"]) == sorted(table["absolute_risk_reduction"], reverse=True)
    assert table.iloc[0]["label"] == "reduce_load"


def test_joint_intervention_applies_all_components(twin, batches) -> None:
    batch = batches[ScenarioName.COOLING_BLOCKAGE]
    res = twin.simulate(batch, [Intervention("coolant_command", 0.6, START), Intervention("operating_load", 0.5, START)])
    np.testing.assert_array_equal(res.latent["coolant_command"][START:], 0.6)
    np.testing.assert_array_equal(res.latent["operating_load"][START:], 0.5)


# --------------------------------------------------------------------------- validation


@pytest.mark.parametrize(
    ("interventions", "message"),
    [
        ([Intervention("not_a_variable", 1.0)], "Unknown intervention variable"),
        ([Intervention("failure_risk", 0.0)], "outcome"),
        ([Intervention("failure_event", 0.0)], "outcome"),
        ([Intervention("coolant_command", 1.5)], "outside the physical range"),
        ([Intervention("coolant_command", float("nan"))], "outside the physical range"),
        ([Intervention("coolant_command", 0.5, 800)], "start_step"),
        ([Intervention("coolant_command", 0.5, 100, 100)], "end_step"),
        ([Intervention("coolant_command", 0.5, 0, 300), Intervention("coolant_command", 0.6, 200)], "overlapping"),
    ],
)
def test_invalid_interventions_are_rejected(twin, batches, interventions, message) -> None:
    with pytest.raises(InterventionError, match=message):
        twin.simulate(batches[ScenarioName.NORMAL_OPERATION], interventions)


def test_empty_intervention_set_is_rejected() -> None:
    with pytest.raises(InterventionError):
        simulate_intervention(ScenarioName.NORMAL_OPERATION, [], n_episodes=1)
