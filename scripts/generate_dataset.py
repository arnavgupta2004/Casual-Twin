#!/usr/bin/env python
"""Generate CausalTwin synthetic telemetry and export the ground-truth DAG.

Examples:
    python scripts/generate_dataset.py --sample
    python scripts/generate_dataset.py --episodes-per-scenario 50 --steps 720 --seed 42
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

import causaltwin
from causaltwin.data.generator import save_csv
from causaltwin.data.validation import scenario_risk_summary, validate_telemetry
from causaltwin.simulator.digital_twin import DigitalTwin
from causaltwin.simulator.episodes import build_batch
from causaltwin.simulator.graph import write_ground_truth
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS
from causaltwin.simulator.scenarios import ScenarioName
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger("causaltwin.scripts.generate")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--episodes-per-scenario", type=int, default=20)
    parser.add_argument("--steps", type=int, default=720, help="recorded one-minute steps per episode")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--scenarios", nargs="+", default=[s.value for s in ScenarioName],
                        choices=[s.value for s in ScenarioName])
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data" / "generated")
    parser.add_argument("--include-latent", action="store_true",
                        help="also write the noise-free latent states (for evaluation only)")
    parser.add_argument("--sample", action="store_true",
                        help="write the small committed demo sample to data/samples/ (2 episodes x 720 steps per scenario)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    configure_logging("INFO", json_output=False)
    if args.sample:
        args.episodes_per_scenario, args.steps, args.seed = 2, 720, 42
        args.out_dir = REPO_ROOT / "data" / "samples"
        args.include_latent = True

    twin = DigitalTwin(DEFAULT_PARAMETERS)
    observed_frames, latent_frames, contexts = [], [], []
    for scenario in args.scenarios:
        batch = build_batch(scenario, args.episodes_per_scenario, args.seed, args.steps)
        result = twin.simulate(batch)
        observed_frames.append(result.to_frame("observed"))
        if args.include_latent:
            latent_frames.append(result.to_frame("latent"))
        for eid, ctx in zip(batch.episode_ids, batch.contexts, strict=True):
            contexts.append({"episode_id": eid, "scenario": ctx.scenario, **ctx.sampled_parameters})
        logger.info("simulated %s (%d episodes)", scenario, args.episodes_per_scenario)

    observed = pd.concat(observed_frames, ignore_index=True)
    validate_telemetry(observed).raise_if_invalid()
    stem = "sample_telemetry" if args.sample else f"telemetry_seed{args.seed}"
    save_csv(observed, args.out_dir / f"{stem}.csv")
    if args.include_latent:
        latent = pd.concat(latent_frames, ignore_index=True)
        validate_telemetry(latent).raise_if_invalid()
        save_csv(latent, args.out_dir / f"{stem}_latent.csv")
    save_csv(pd.DataFrame(contexts), args.out_dir / f"{stem}_episode_contexts.csv")

    metadata = {
        "generated_at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "causaltwin_version": causaltwin.__version__,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "seed": args.seed,
        "episodes_per_scenario": args.episodes_per_scenario,
        "steps_per_episode": args.steps,
        "timestep_minutes": DEFAULT_PARAMETERS.dt_minutes,
        "risk_horizon_minutes": DEFAULT_PARAMETERS.risk_horizon_steps * DEFAULT_PARAMETERS.dt_minutes,
        "scenarios": args.scenarios,
        "n_rows": len(observed),
        "files": {
            "observed": f"{stem}.csv",
            "latent": f"{stem}_latent.csv" if args.include_latent else None,
            "episode_contexts": f"{stem}_episode_contexts.csv",
        },
        "parameters": DEFAULT_PARAMETERS.to_dict(),
        "scenario_risk_summary": json.loads(scenario_risk_summary(observed).to_json(orient="index")),
    }
    (args.out_dir / f"{stem}_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    dag_path = write_ground_truth(REPO_ROOT / "data" / "metadata" / "ground_truth_dag.json")
    logger.info("wrote %d rows to %s; ground truth at %s", len(observed), args.out_dir, dag_path)
    print(scenario_risk_summary(observed)[["mean", "50%", "95%", "events_per_episode"]].round(4).to_string())


if __name__ == "__main__":
    main()
