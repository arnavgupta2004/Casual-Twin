"""Simulator-level properties: determinism, validity, scenario behaviour, failure events."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from causaltwin.data.generator import build_batch, generate_episode, simulate_episodes
from causaltwin.simulator.digital_twin import DigitalTwin
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS as P
from causaltwin.simulator.scenarios import ScenarioName, get_scenario
from causaltwin.simulator.structural_equations import per_step_hazard
from causaltwin.simulator.variables import VARIABLE_INDEX, VARIABLE_NAMES

from .conftest import last_window_means

FAULTS = [s for s in ScenarioName if s is not ScenarioName.NORMAL_OPERATION]


def test_fixed_seed_is_deterministic() -> None:
    a = simulate_episodes(ScenarioName.COOLING_BLOCKAGE, 3, seed=5, n_steps=200)
    b = simulate_episodes(ScenarioName.COOLING_BLOCKAGE, 3, seed=5, n_steps=200)
    for name in VARIABLE_NAMES:
        np.testing.assert_array_equal(a.latent[name], b.latent[name])
        np.testing.assert_array_equal(a.observed[name], b.observed[name])


def test_different_seeds_give_different_episodes() -> None:
    a = simulate_episodes(ScenarioName.NORMAL_OPERATION, 1, seed=1, n_steps=100)
    b = simulate_episodes(ScenarioName.NORMAL_OPERATION, 1, seed=2, n_steps=100)
    assert not np.array_equal(a.latent["outlet_temperature"], b.latent["outlet_temperature"])


def test_episode_is_independent_of_batch_composition() -> None:
    """Episode k is identical whether generated alone or inside a larger batch."""
    batch_frame = simulate_episodes(ScenarioName.BEARING_WEAR, 5, seed=9, n_steps=150).to_frame("observed")
    alone = generate_episode(ScenarioName.BEARING_WEAR, seed=9, episode_index=3, n_steps=150)
    from_batch = batch_frame[batch_frame["episode_id"] == alone["episode_id"].iloc[0]].reset_index(drop=True)
    assert len(from_batch) == 150
    np.testing.assert_array_equal(from_batch[list(VARIABLE_NAMES)].to_numpy(), alone[list(VARIABLE_NAMES)].to_numpy())


def test_scenarios_are_seeded_independently() -> None:
    a = build_batch(ScenarioName.NORMAL_OPERATION, 1, seed=3, n_steps=50)
    b = build_batch(ScenarioName.OVERLOAD_CONDITION, 1, seed=3, n_steps=50)
    assert not np.array_equal(a.noise["structural:ambient_temperature"], b.noise["structural:ambient_temperature"])


@pytest.mark.parametrize("scenario", list(ScenarioName))
def test_latent_states_are_finite_and_within_physical_ranges(results, scenario) -> None:
    result = results[scenario]
    for name in VARIABLE_NAMES:
        spec = VARIABLE_INDEX[name]
        for values in (result.latent[name], result.observed[name]):
            assert np.isfinite(values).all(), name
            assert values.min() >= spec.valid_min and values.max() <= spec.valid_max, name
    risk = result.latent["failure_risk"]
    assert risk.min() > 0.0 and risk.max() < 1.0 + 1e-12
    assert set(np.unique(result.latent["failure_event"])) <= {0.0, 1.0}


def test_warmup_removes_initialisation_transient(results) -> None:
    """Outlet temperature at the first recorded step is already near its slow equilibrium."""
    t_out = results[ScenarioName.NORMAL_OPERATION].latent["outlet_temperature"]
    first_jump = np.abs(t_out[1] - t_out[0])
    assert first_jump.max() < 1.0


def test_no_unrealistic_jumps_in_normal_operation(results) -> None:
    latent = results[ScenarioName.NORMAL_OPERATION].latent
    limits = {"ambient_temperature": 0.5, "operating_load": 0.06, "outlet_temperature": 1.5,
              "bearing_temperature": 1.5, "pump_efficiency": 0.01, "blockage_index": 0.01}
    for name, limit in limits.items():
        assert np.abs(np.diff(latent[name], axis=0)).max() < limit, name


@pytest.mark.parametrize("scenario", list(ScenarioName))
def test_bearing_wear_never_decreases(results, scenario) -> None:
    assert np.all(np.diff(results[scenario].latent["bearing_wear"], axis=0) >= 0)


def test_normal_operation_is_low_risk(results) -> None:
    risk = results[ScenarioName.NORMAL_OPERATION].latent["failure_risk"]
    assert risk.mean() < 0.03
    assert np.quantile(risk, 0.99) < 0.05


@pytest.mark.parametrize("scenario", FAULTS)
def test_each_fault_scenario_raises_late_episode_risk_above_normal(results, scenario) -> None:
    normal = last_window_means(results[ScenarioName.NORMAL_OPERATION], "failure_risk")
    fault = last_window_means(results[scenario], "failure_risk")
    assert fault.mean() > 2 * normal.mean()
    assert stats.mannwhitneyu(fault, normal, alternative="greater").pvalue < 1e-3


def test_fault_signatures_follow_physics(results) -> None:
    def late(scenario: ScenarioName, var: str) -> float:
        return float(last_window_means(results[scenario], var).mean())

    normal = ScenarioName.NORMAL_OPERATION
    # Blockage: less flow, higher discharge pressure, hotter coolant.
    assert late(ScenarioName.COOLING_BLOCKAGE, "effective_coolant_flow") < 0.5 * late(normal, "effective_coolant_flow")
    assert late(ScenarioName.COOLING_BLOCKAGE, "coolant_pressure") > late(normal, "coolant_pressure") + 1.0
    assert late(ScenarioName.COOLING_BLOCKAGE, "outlet_temperature") > late(normal, "outlet_temperature") + 15
    # Pump degradation: less flow AND lower pressure (distinguishes it from blockage).
    assert late(ScenarioName.PUMP_DEGRADATION, "effective_coolant_flow") < late(normal, "effective_coolant_flow")
    assert late(ScenarioName.PUMP_DEGRADATION, "coolant_pressure") < late(normal, "coolant_pressure")
    # Bearing wear: vibration and bearing temperature, not coolant temperature.
    assert late(ScenarioName.BEARING_WEAR, "vibration") > 2 * late(normal, "vibration")
    assert late(ScenarioName.BEARING_WEAR, "bearing_temperature") > late(normal, "bearing_temperature") + 20
    assert abs(late(ScenarioName.BEARING_WEAR, "outlet_temperature") - late(normal, "outlet_temperature")) < 3
    # Overload: current above rating, more heat.
    assert late(ScenarioName.OVERLOAD_CONDITION, "motor_current") > P.current_rated_a
    assert late(ScenarioName.OVERLOAD_CONDITION, "heat_generation") > late(normal, "heat_generation") + 10


def test_faults_progress_after_onset(batches, results) -> None:
    batch = batches[ScenarioName.COOLING_BLOCKAGE]
    blockage = results[ScenarioName.COOLING_BLOCKAGE].latent["blockage_index"]
    for j, ctx in enumerate(batch.contexts):
        onset = int(ctx.sampled_parameters["blockage_onset_step"])
        assert blockage[-1, j] > blockage[onset, j] + 0.4


def test_coolant_controller_respects_its_authority_limits(results) -> None:
    for result in results.values():
        u = result.latent["coolant_command"]
        assert u.max() <= P.coolant_auto_max and u.min() >= P.coolant_auto_min


def test_failure_events_match_the_implied_hazard(results) -> None:
    """Event counts are consistent with the Poisson-binomial law implied by the risk."""
    expected = variance = observed = 0.0
    for result in results.values():
        h = per_step_hazard(result.latent["failure_risk"], P.risk_horizon_steps)
        expected += h.sum()
        variance += (h * (1 - h)).sum()
        observed += result.latent["failure_event"].sum()
    z = (observed - expected) / np.sqrt(variance)
    assert abs(z) < 4, f"observed {observed}, expected {expected:.1f}"


def test_failure_events_are_more_frequent_in_fault_scenarios(results) -> None:
    normal_rate = results[ScenarioName.NORMAL_OPERATION].latent["failure_event"].mean()
    for scenario in (ScenarioName.COOLING_BLOCKAGE, ScenarioName.OVERLOAD_CONDITION, ScenarioName.BEARING_WEAR):
        assert results[scenario].latent["failure_event"].mean() > 3 * normal_rate


def test_observed_telemetry_adds_documented_sensor_noise(results) -> None:
    result = results[ScenarioName.NORMAL_OPERATION]
    for name in ("outlet_temperature", "motor_current", "effective_coolant_flow"):
        residual = result.observed[name] - result.latent[name]
        assert residual.std() == pytest.approx(VARIABLE_INDEX[name].sensor_noise_sd, rel=0.1)
    np.testing.assert_array_equal(result.observed["coolant_command"], result.latent["coolant_command"])
    np.testing.assert_array_equal(result.observed["failure_risk"], result.latent["failure_risk"])


def test_unknown_scenario_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown scenario"):
        get_scenario("MELTDOWN")


def test_simulation_rejects_mismatched_episode_batches() -> None:
    from causaltwin.simulator.dynamics import sample_noise, stack_episodes
    from causaltwin.simulator.scenarios import sample_episode_context

    rng = np.random.default_rng(0)
    c1 = sample_episode_context(ScenarioName.NORMAL_OPERATION, rng, 10, P)
    c2 = sample_episode_context(ScenarioName.NORMAL_OPERATION, rng, 20, P)
    with pytest.raises(ValueError, match="share n_steps"):
        stack_episodes(["a", "b"], [c1, c2], [sample_noise(rng, 130), sample_noise(rng, 140)])
    assert DigitalTwin().params == P
