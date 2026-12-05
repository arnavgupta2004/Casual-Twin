"""Data adapter, preprocessing and episode-boundary tests for the discovery package."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from causaltwin.discovery.config import DISCOVERY_VARIABLES, EXCLUDED_OUTCOME_COLUMNS, METADATA_COLUMNS, PreprocessingConfig
from causaltwin.discovery.data_adapter import (
    TelemetryValidationError,
    prepare_episodes,
    select_discovery_variables,
)
from causaltwin.discovery.pcmci_plus import build_tigramite_dataframe
from causaltwin.discovery.preprocessing import preprocess


def make_frame(n_episodes: int = 3, n_steps: int = 20, seed: int = 0, scenario: str = "S") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for e in range(n_episodes):
        for t in range(n_steps):
            row = {"episode_id": f"ep{e}", "scenario": scenario, "timestep": t, "time_minutes": float(t),
                   "failure_risk": 0.1, "failure_event": 0}
            row.update({v: float(rng.normal() + 100 * e) for v in DISCOVERY_VARIABLES})
            rows.append(row)
    return pd.DataFrame(rows)


def test_fourteen_discovery_variables_in_fixed_order() -> None:
    assert len(DISCOVERY_VARIABLES) == 14
    assert len(set(DISCOVERY_VARIABLES)) == 14
    assert DISCOVERY_VARIABLES[0] == "ambient_temperature" and DISCOVERY_VARIABLES[-1] == "bearing_temperature"


def test_discovery_variables_match_phase1_catalogue_minus_outcomes() -> None:
    from causaltwin.simulator.variables import VARIABLE_NAMES

    assert set(DISCOVERY_VARIABLES) == set(VARIABLE_NAMES) - set(EXCLUDED_OUTCOME_COLUMNS)


@pytest.mark.parametrize("column", ["failure_risk", "failure_event"])
def test_outcomes_are_rejected_as_features(column: str) -> None:
    assert column not in DISCOVERY_VARIABLES
    with pytest.raises(TelemetryValidationError):
        select_discovery_variables((*DISCOVERY_VARIABLES[:3], column))


@pytest.mark.parametrize("column", METADATA_COLUMNS)
def test_metadata_is_rejected_as_features(column: str) -> None:
    assert column not in DISCOVERY_VARIABLES
    with pytest.raises(TelemetryValidationError):
        select_discovery_variables((DISCOVERY_VARIABLES[0], column))


def test_prepared_arrays_hold_only_the_14_variables() -> None:
    data = prepare_episodes(make_frame(), expected_steps=20)
    assert data.var_names == DISCOVERY_VARIABLES
    assert all(a.shape == (20, 14) for a in data.arrays)


def test_episodes_are_grouped_and_kept_separate() -> None:
    frame = make_frame(n_episodes=3)
    data = prepare_episodes(frame, expected_steps=20)
    assert data.n_episodes == 3
    assert data.episode_ids == ("ep0", "ep1", "ep2")
    for k, arr in enumerate(data.arrays):
        expected = frame[frame.episode_id == f"ep{k}"][list(DISCOVERY_VARIABLES)].to_numpy()
        np.testing.assert_array_equal(arr, expected)


def test_rows_are_sorted_by_timestep_within_each_episode() -> None:
    frame = make_frame(n_episodes=2)
    shuffled = frame.sample(frac=1.0, random_state=3)
    a = prepare_episodes(frame, expected_steps=20)
    b = prepare_episodes(shuffled, expected_steps=20)
    ordered = dict(zip(a.episode_ids, a.arrays, strict=True))
    for eid, arr in zip(b.episode_ids, b.arrays, strict=True):
        np.testing.assert_array_equal(arr, ordered[eid])


def test_missing_timestep_is_detected() -> None:
    frame = make_frame().query("not (episode_id == 'ep1' and timestep == 7)")
    with pytest.raises(TelemetryValidationError, match="gap"):
        prepare_episodes(frame, expected_steps=None)


def test_duplicated_timestep_is_detected() -> None:
    frame = make_frame()
    frame = pd.concat([frame, frame.iloc[[5]]], ignore_index=True)
    with pytest.raises(TelemetryValidationError, match="duplicated"):
        prepare_episodes(frame, expected_steps=None)


def test_wrong_episode_length_is_detected() -> None:
    with pytest.raises(TelemetryValidationError, match="expected 720"):
        prepare_episodes(make_frame(n_steps=20), expected_steps=720)


def test_non_finite_values_are_never_dropped_silently() -> None:
    frame = make_frame()
    frame.loc[3, "vibration"] = np.nan
    with pytest.raises(TelemetryValidationError, match="NaN"):
        prepare_episodes(frame, expected_steps=20)


def test_missing_variable_column_is_detected() -> None:
    with pytest.raises(TelemetryValidationError, match="missing"):
        prepare_episodes(make_frame().drop(columns=["coolant_pressure"]), expected_steps=20)


def test_episode_with_two_scenario_labels_is_rejected() -> None:
    frame = make_frame()
    frame.loc[0, "scenario"] = "OTHER"
    with pytest.raises(TelemetryValidationError, match="scenario"):
        prepare_episodes(frame, expected_steps=20)


def test_scenario_subset_and_window() -> None:
    frame = pd.concat([make_frame(2, scenario="A"), make_frame(2, seed=1, scenario="B").assign(
        episode_id=lambda f: "b" + f.episode_id)], ignore_index=True)
    data = prepare_episodes(frame, expected_steps=20)
    only_b = data.for_scenarios(["B"])
    assert set(only_b.scenarios) == {"B"} and only_b.n_episodes == 2
    win = data.window(5, 15)
    assert win.steps_per_episode == (10,) * 4 and set(win.start_steps) == {5}
    np.testing.assert_array_equal(win.arrays[0], data.arrays[0][5:15])
    with pytest.raises(TelemetryValidationError):
        data.window(10, 30)


def test_no_artificial_transitions_between_episodes() -> None:
    """Tigramite multiple mode must never pair the last step of one episode with the first of the next."""
    pytest.importorskip("tigramite")
    frame = make_frame(n_episodes=2, n_steps=10)
    data = prepare_episodes(frame, expected_steps=10)
    df = build_tigramite_dataframe(data)
    j = DISCOVERY_VARIABLES.index("vibration")
    array, _, _ = df.construct_array(X=[(j, -1)], Y=[(j, 0)], Z=[], tau_max=1)
    pairs = set(zip(array[0], array[1], strict=True))
    last_of_first = data.arrays[0][-1, j]
    first_of_second = data.arrays[1][0, j]
    assert (last_of_first, first_of_second) not in pairs
    # every pair is a genuine within-episode transition
    genuine = {(a[t - 1, j], a[t, j]) for a in data.arrays for t in range(1, a.shape[0])}
    assert pairs <= genuine


def test_tigramite_multiple_dataset_adapter() -> None:
    pytest.importorskip("tigramite")
    data = prepare_episodes(make_frame(n_episodes=3), expected_steps=20)
    df = build_tigramite_dataframe(data)
    assert df.analysis_mode == "multiple"
    assert sorted(df.values.keys()) == [0, 1, 2]
    assert list(df.var_names) == list(DISCOVERY_VARIABLES)
    for k in range(3):
        np.testing.assert_array_equal(df.values[k], data.arrays[k])


def test_pooled_zscore_is_shared_across_episodes() -> None:
    data = prepare_episodes(make_frame(n_episodes=3), expected_steps=20)
    scaled, summary = preprocess(data, PreprocessingConfig(expected_steps=20))
    stacked = np.concatenate(scaled.arrays)
    np.testing.assert_allclose(stacked.mean(axis=0), 0, atol=1e-12)
    np.testing.assert_allclose(stacked.std(axis=0), 1, atol=1e-12)
    # between-episode offsets (100 per episode) survive: not per-episode normalisation
    means = [a.mean(axis=0)[0] for a in scaled.arrays]
    assert means[0] < means[1] < means[2]
    assert summary is not None and set(summary.means) == set(DISCOVERY_VARIABLES)


def test_first_difference_stays_inside_episodes() -> None:
    data = prepare_episodes(make_frame(n_episodes=2, n_steps=10), expected_steps=10)
    diffed, _ = preprocess(data, PreprocessingConfig(transform="first_difference", scaling="none", expected_steps=10))
    assert diffed.steps_per_episode == (9, 9)
    np.testing.assert_allclose(diffed.arrays[1], np.diff(data.arrays[1], axis=0))


def test_constant_variable_is_reported() -> None:
    frame = make_frame()
    frame["coolant_command"] = 0.5
    data = prepare_episodes(frame, expected_steps=20)
    with pytest.raises(TelemetryValidationError, match="constant"):
        preprocess(data, PreprocessingConfig(expected_steps=20))


def test_phase1_telemetry_is_accepted_and_reproducible() -> None:
    from causaltwin.data.generator import generate_scenario

    a = prepare_episodes(generate_scenario("COOLING_BLOCKAGE", 2, seed=9))
    b = prepare_episodes(generate_scenario("COOLING_BLOCKAGE", 2, seed=9))
    assert a.n_episodes == 2 and a.steps_per_episode == (720, 720)
    for x, y in zip(a.arrays, b.arrays, strict=True):
        np.testing.assert_array_equal(x, y)
