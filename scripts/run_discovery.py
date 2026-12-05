#!/usr/bin/env python
"""Run one causal-discovery experiment on OBSERVED CausalTwin telemetry.

Discovery runs first and sees only the observed telemetry table. Unless
--no-evaluate is given, the result is scored against the ground truth
afterwards, by the separate evaluation package.

Examples:
    python scripts/run_discovery.py --method pcmci-plus --test parcorr --episodes-per-scenario 50 --seed 42 --tau-max 1
    python scripts/run_discovery.py --method pcmci-plus --test gpdc --episodes-per-scenario 1 --window 300 500 --seed 42
    python scripts/run_discovery.py --method pc --episodes-per-scenario 200 --scenarios BEARING_WEAR --seed 42
    python scripts/run_discovery.py --input data/samples/sample_telemetry.csv --method pcmci-plus
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from causaltwin.discovery import (
    DISCOVERY_VARIABLES,
    PCMCIPlusConfig,
    PreprocessingConfig,
    StaticBaselineConfig,
    discover,
    prepare_episodes,
)
from causaltwin.discovery.serialization import environment_info, result_to_dict, save_result, write_json
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ("NORMAL_OPERATION", "COOLING_BLOCKAGE", "PUMP_DEGRADATION", "BEARING_WEAR", "OVERLOAD_CONDITION")
logger = logging.getLogger("causaltwin.scripts.run_discovery")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--method", choices=["pcmci-plus", "pc", "ges"], default="pcmci-plus")
    p.add_argument("--test", choices=["parcorr", "gpdc"], default="parcorr")
    p.add_argument("--input", type=Path, help="observed telemetry CSV (default: generate with the simulator)")
    p.add_argument("--scenarios", nargs="+", default=list(SCENARIOS), choices=SCENARIOS)
    p.add_argument("--episodes-per-scenario", type=int, default=50)
    p.add_argument("--steps", type=int, default=720)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--tau-min", type=int, default=0)
    p.add_argument("--tau-max", type=int, default=1)
    p.add_argument("--pc-alpha", type=float, default=0.01)
    p.add_argument("--fdr-method", choices=["fdr_bh", "none"], default="fdr_bh")
    p.add_argument("--window", type=int, nargs=2, metavar=("START", "STOP"))
    p.add_argument("--transform", choices=["levels", "first_difference"], default="levels")
    p.add_argument("--gpdc-max-samples", type=int, default=2500)
    p.add_argument("--transition-step", type=int, default=360, help="PC/GES: t of the (t-1, t) transition")
    p.add_argument("--static-alpha", type=float, default=0.01)
    p.add_argument("--no-temporal-tiers", action="store_true", help="PC: do not forbid t -> t-1 edges")
    p.add_argument("--no-evaluate", action="store_true")
    p.add_argument("--out-dir", type=Path)
    return p.parse_args()


def load_observed(args: argparse.Namespace) -> tuple[pd.DataFrame, dict[str, object]]:
    if args.input is not None:
        frame = pd.read_csv(args.input)
        if "_latent" in args.input.name:
            raise SystemExit("refusing to run primary discovery on a latent-state file")
        frame = frame[frame["scenario"].isin(args.scenarios)]
        return frame, {"source": "csv", "path": str(args.input), "view": "observed"}
    from causaltwin.data.generator import generate_scenario

    frame = pd.concat([generate_scenario(s, args.episodes_per_scenario, seed=args.seed, n_steps=args.steps)
                       for s in args.scenarios], ignore_index=True)
    return frame, {"source": "causaltwin.data.generator.generate_scenario", "view": "observed",
                   "seed": args.seed, "episodes_per_scenario": args.episodes_per_scenario,
                   "steps": args.steps, "scenarios": list(args.scenarios)}


def main() -> None:
    args = parse_args()
    configure_logging("INFO", json_output=False)
    started = datetime.now(tz=UTC)
    tag = f"{args.method}-{args.test}" if args.method == "pcmci-plus" else args.method
    out_dir = args.out_dir or REPO_ROOT / "data" / "generated" / "discovery" / f"run_{tag}_seed{args.seed}"

    t0 = time.perf_counter()
    frame, provenance = load_observed(args)
    data = prepare_episodes(frame, expected_steps=args.steps, provenance=provenance)
    del frame
    pcmci = PCMCIPlusConfig(test=args.test, tau_min=args.tau_min, tau_max=args.tau_max, pc_alpha=args.pc_alpha,
                            fdr_method=args.fdr_method, seed=args.seed, gpdc_max_samples=args.gpdc_max_samples)
    pre = PreprocessingConfig(expected_steps=args.steps, transform=args.transform,
                              window=tuple(args.window) if args.window else None)
    static = StaticBaselineConfig(method=args.method if args.method != "pcmci-plus" else "pc",
                                  transition_step=args.transition_step, alpha=args.static_alpha,
                                  temporal_tiers=not args.no_temporal_tiers)
    logger.info("discovering on %d episodes (%d time points)", data.n_episodes, data.total_samples)
    result = discover(data, args.method, pcmci=pcmci, preprocessing=pre, static=static)
    paths = save_result(result, out_dir)
    logger.info("discovery done in %.1f s: %s", result.runtime_seconds, result.graph.counts())

    metadata = {
        "started_at": started.isoformat(timespec="seconds"),
        "algorithm": result.method,
        "conditional_independence_test": result.metadata.get("ci_test") if args.method == "pcmci-plus"
        else ("fisherz" if args.method == "pc" else "Gaussian BIC score"),
        "random_seed": args.seed,
        "n_episodes": result.n_episodes,
        "time_steps_per_episode": args.steps,
        "analysed_time_points": result.total_samples,
        "variables": list(DISCOVERY_VARIABLES),
        "excluded_columns": ["failure_risk", "failure_event", "episode_id", "scenario", "timestep", "time_minutes"],
        "config": result.config,
        "lag_configuration": {"tau_min": args.tau_min, "tau_max": args.tau_max},
        "significance_threshold": args.pc_alpha if args.method == "pcmci-plus" else args.static_alpha,
        "fdr_method": args.fdr_method if args.method == "pcmci-plus" else None,
        "discovery_runtime_seconds": result.runtime_seconds,
        "total_runtime_seconds": None,
        "input_data_provenance": provenance,
        "environment": environment_info(),
        "result_metadata": result.metadata,
    }

    if not args.no_evaluate:
        # Evaluation is imported only now, after discovery has produced its output.
        from causaltwin.discovery.result_schemas import TimeSeriesGraph
        from causaltwin.evaluation.graph_metrics import evaluate_time_series, evaluate_two_slice
        from causaltwin.evaluation.ground_truth import induced_reference

        ref = induced_reference()
        if isinstance(result.graph, TimeSeriesGraph):
            ev = evaluate_time_series(result.graph, ref)
            ev["edge_table"].to_csv(out_dir / "edge_evaluation.csv", index=False)
            pd.DataFrame(ev["lagged_by_lag"]).to_csv(out_dir / "metrics_by_lag.csv", index=False)
            metrics = {k: v for k, v in ev.items() if k != "edge_table"}
            if result.unpruned_graph is not None:
                ev_raw = evaluate_time_series(result.unpruned_graph, ref)
                metrics["unpruned_pcmciplus_graph"] = {k: v for k, v in ev_raw.items() if k != "edge_table"}
        else:
            ev = evaluate_two_slice(result.graph, ref)
            ev["edge_table"].to_csv(out_dir / "edge_evaluation.csv", index=False)
            metrics = {k: v for k, v in ev.items() if k != "edge_table"}
        write_json(metrics, out_dir / "graph_metrics.json")
        print(json.dumps({k: v for k, v in metrics.items() if k in ("contemporaneous", "lagged_by_lag", "all", "shd")},
                         indent=1, default=str)[:4000])

    metadata["total_runtime_seconds"] = time.perf_counter() - t0
    write_json(metadata, out_dir / "run_metadata.json")
    write_json(result_to_dict(result), paths["graph"])
    logger.info("outputs in %s", out_dir)


if __name__ == "__main__":
    main()
