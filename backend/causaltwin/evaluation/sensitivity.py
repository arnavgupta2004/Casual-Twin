"""Data generation for discovery experiments, including noise and latent ablations.

This lives in the evaluation package because it uses simulator internals
(the noise bank and sensor-noise levels). Discovery code only ever receives
the resulting telemetry table.

Noise sensitivity re-observes the *same* latent trajectories with the *same*
standard-normal sensor-noise draws, scaled by ``k``:

    observed_k = clip(latent + k * sigma_sensor * z, physical range)

so ``k = 1`` reproduces the default observed telemetry exactly, and ``k = 2, 4``
differ only in measurement-noise SD (common random numbers). Variables with
``sigma_sensor = 0`` (``coolant_command``) are unchanged. Generated data are
new tables; nothing on disk is modified.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import numpy as np
import pandas as pd

from causaltwin.simulator.digital_twin import DigitalTwin
from causaltwin.simulator.dynamics import sensor_noise_key
from causaltwin.simulator.episodes import build_batch
from causaltwin.simulator.scenarios import ScenarioName
from causaltwin.simulator.variables import VARIABLE_INDEX

ALL_SCENARIOS: tuple[str, ...] = tuple(s.value for s in ScenarioName)
View = Literal["observed", "latent"]


def generate_telemetry(
    scenarios: Sequence[str] = ALL_SCENARIOS,
    episodes_per_scenario: int = 50,
    seed: int = 42,
    n_steps: int = 720,
    noise_factor: float = 1.0,
    view: View = "observed",
) -> pd.DataFrame:
    """Telemetry for ``scenarios`` with optional measurement-noise scaling.

    ``view='latent'`` is the ORACLE / NO-MEASUREMENT-NOISE ablation and must
    never be reported as a primary result.
    """
    if noise_factor < 0:
        raise ValueError("noise_factor must be >= 0")
    if view == "latent" and noise_factor != 1.0:
        raise ValueError("noise_factor only applies to observed telemetry")
    twin = DigitalTwin()
    frames = []
    for scenario in scenarios:
        batch = build_batch(scenario, episodes_per_scenario, seed, n_steps)
        result = twin.simulate(batch)
        frame = result.to_frame("latent" if view == "latent" else "observed")
        if view == "observed" and noise_factor != 1.0:
            warm = batch.warmup_steps
            for name, spec in VARIABLE_INDEX.items():
                if spec.sensor_noise_sd <= 0:
                    continue
                z = np.asarray(batch.noise[sensor_noise_key(name)])[warm:]
                values = np.clip(result.latent[name] + noise_factor * spec.sensor_noise_sd * z,
                                 spec.valid_min, spec.valid_max)
                frame[name] = values.T.reshape(-1)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


#: Non-overlapping operating windows used for the temporal-robustness experiment.
DEFAULT_WINDOWS: dict[str, tuple[int, int]] = {"early": (0, 240), "middle": (240, 480), "late": (480, 720)}
