"""Dataset generation, schema, CSV round-trip and validation."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from causaltwin.data.generator import generate_dataset, generate_scenario, save_csv
from causaltwin.data.schemas import SCENARIO_LABELS, TELEMETRY_COLUMNS
from causaltwin.data.validation import (
    DataValidationError,
    correlation_matrix,
    scenario_risk_summary,
    validate_telemetry,
)
from causaltwin.simulator.scenarios import ScenarioName


@pytest.fixture(scope="module")
def dataset() -> pd.DataFrame:
    return generate_dataset(n_episodes_per_scenario=2, seed=13, n_steps=240)


def test_combined_dataset_has_all_scenarios_and_schema(dataset) -> None:
    assert list(dataset.columns) == list(TELEMETRY_COLUMNS)
    assert sorted(dataset["scenario"].unique()) == sorted(SCENARIO_LABELS)
    assert dataset["episode_id"].nunique() == 10
    assert len(dataset) == 10 * 240
    assert dataset["failure_event"].dtype == np.int64
    validate_telemetry(dataset).raise_if_invalid()


def test_generation_is_deterministic(dataset) -> None:
    again = generate_dataset(n_episodes_per_scenario=2, seed=13, n_steps=240)
    pd.testing.assert_frame_equal(dataset, again)


def test_csv_round_trip(tmp_path: Path, dataset) -> None:
    path = save_csv(dataset, tmp_path / "nested" / "telemetry.csv")
    loaded = pd.read_csv(path)
    assert list(loaded.columns) == list(TELEMETRY_COLUMNS)
    numeric = [c for c in TELEMETRY_COLUMNS if c not in ("episode_id", "scenario")]
    np.testing.assert_allclose(loaded[numeric].to_numpy(float), dataset[numeric].to_numpy(float), rtol=1e-5)
    validate_telemetry(loaded).raise_if_invalid()


def test_latent_view_is_available_and_differs_from_observed() -> None:
    observed = generate_scenario(ScenarioName.NORMAL_OPERATION, 1, seed=3, n_steps=100)
    latent = generate_scenario(ScenarioName.NORMAL_OPERATION, 1, seed=3, n_steps=100, view="latent")
    assert not np.allclose(observed["outlet_temperature"], latent["outlet_temperature"])
    pd.testing.assert_series_equal(observed["failure_risk"], latent["failure_risk"])


def test_validation_detects_corruption(dataset) -> None:
    corrupted = dataset.copy()
    corrupted.loc[5, "outlet_temperature"] = np.nan
    corrupted.loc[6, "failure_risk"] = 1.5
    corrupted.loc[7, "failure_event"] = 2
    report = validate_telemetry(corrupted)
    assert not report.ok
    text = " ".join(report.errors)
    assert "non-finite" in text and "failure_risk" in text and "binary" in text
    with pytest.raises(DataValidationError):
        report.raise_if_invalid()


def test_validation_detects_missing_columns_and_broken_time_index(dataset) -> None:
    assert not validate_telemetry(dataset.drop(columns=["vibration"])).ok
    shuffled = dataset.copy()
    shuffled.loc[0, "timestep"] = 99
    assert any("non-contiguous" in e for e in validate_telemetry(shuffled).errors)


def test_descriptive_summaries(dataset) -> None:
    summary = scenario_risk_summary(dataset)
    assert list(summary.index) == list(SCENARIO_LABELS)
    assert (summary["mean"].between(0, 1)).all()
    corr = correlation_matrix(dataset)
    assert np.allclose(np.diag(corr.to_numpy()), 1.0)
