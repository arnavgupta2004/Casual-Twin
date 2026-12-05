#!/usr/bin/env python
"""Benchmark causal discovery against the CausalTwin ground truth.

Stages (select with --experiments):
  alpha_select  choose pc_alpha WITHOUT ground truth on development episodes (dev seed)
  primary       PCMCI+/ParCorr, pooled scenarios, observed telemetry, evaluation seed
  scenario      the same, separately for each scenario
  stability     episode-level subsampling of the primary data -> edge frequencies
  sample_size   pooled runs at several episode counts, independent seeds
  noise         measurement-noise SD x1, x2, x4 (common random numbers)
  window        early / middle / late operating windows
  alpha         report-only sweep of pc_alpha on the evaluation data (not used for selection)
  difference    first-differenced data (different causal question; sensitivity only)
  latent        ORACLE / NO-MEASUREMENT-NOISE ablation (never a primary result)
  gpdc          PCMCI+/GPDC and PCMCI+/ParCorr on the identical small subset
  static        two-slice PC (with/without temporal tiers) and GES, per scenario and pooled

Example:
    python scripts/benchmark_discovery.py --episodes-per-scenario 50 --seed 42 --workers 8
"""

from __future__ import annotations

import argparse
import logging
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from causaltwin.discovery import DISCOVERY_VARIABLES, PCMCIPlusConfig, PreprocessingConfig, StaticBaselineConfig
from causaltwin.discovery.serialization import environment_info, result_to_dict, save_result, write_json
from causaltwin.evaluation.benchmark import ExperimentCell, cell_to_dict, rows_frame, run_cells
from causaltwin.evaluation.bootstrap import (
    annotate_stability_with_truth,
    edge_stability,
    episode_resamples,
    stability_matrix,
)
from causaltwin.evaluation.ground_truth import induced_reference
from causaltwin.evaluation.sensitivity import ALL_SCENARIOS, DEFAULT_WINDOWS
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
ALL_EXPERIMENTS = ("alpha_select", "primary", "scenario", "stability", "sample_size", "noise", "window", "alpha",
                   "difference", "latent", "gpdc", "static")
logger = logging.getLogger("causaltwin.scripts.benchmark")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--experiments", nargs="+", default=list(ALL_EXPERIMENTS), choices=ALL_EXPERIMENTS)
    p.add_argument("--episodes-per-scenario", type=int, default=50)
    p.add_argument("--seed", type=int, default=42, help="evaluation seed")
    p.add_argument("--dev-seed", type=int, default=1001, help="development seed for pc_alpha selection")
    p.add_argument("--dev-episodes-per-scenario", type=int, default=10)
    p.add_argument("--alpha-candidates", type=float, nargs="+", default=[0.001, 0.005, 0.01, 0.05])
    p.add_argument("--pc-alpha", type=float, help="skip alpha_select and use this value")
    p.add_argument("--fdr-method", choices=["fdr_bh", "none"], default="fdr_bh")
    p.add_argument("--sample-sizes", type=int, nargs="+", default=[10, 25, 50, 100])
    p.add_argument("--sample-size-replicates", type=int, default=2)
    p.add_argument("--noise-factors", type=float, nargs="+", default=[1.0, 2.0, 4.0])
    p.add_argument("--stability-resamples", type=int, default=20)
    p.add_argument("--stability-fraction", type=float, default=0.5)
    p.add_argument("--gpdc-episodes-per-scenario", type=int, default=1)
    p.add_argument("--gpdc-window", type=int, nargs=2, default=[300, 500])
    p.add_argument("--gpdc-scenarios", nargs="+", default=list(ALL_SCENARIOS))
    p.add_argument("--gpdc-replicates", type=int, default=2)
    p.add_argument("--gpdc-max-samples", type=int, default=2500)
    p.add_argument("--static-episodes", type=int, nargs="+", default=[50, 200])
    p.add_argument("--transition-step", type=int, default=360)
    p.add_argument("--static-alpha", type=float, default=0.01)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--out-dir", type=Path)
    return p.parse_args()


def select_alpha(args: argparse.Namespace) -> dict[str, Any]:
    from causaltwin.discovery import prepare_episodes
    from causaltwin.discovery.pcmci_plus import select_pc_alpha
    from causaltwin.evaluation.sensitivity import generate_telemetry

    frame = generate_telemetry(ALL_SCENARIOS, args.dev_episodes_per_scenario, args.dev_seed)
    dev = prepare_episodes(frame, provenance={"source": "generate_telemetry", "seed": args.dev_seed,
                                              "episodes_per_scenario": args.dev_episodes_per_scenario,
                                              "purpose": "pc_alpha selection (development data)"})
    return select_pc_alpha(dev, tuple(args.alpha_candidates))


def main() -> None:
    args = parse_args()
    configure_logging("INFO", json_output=False)
    started = datetime.now(tz=UTC)
    t_start = time.perf_counter()
    out = args.out_dir or REPO_ROOT / "data" / "generated" / "discovery" / f"benchmark_seed{args.seed}_e{args.episodes_per_scenario}"
    out.mkdir(parents=True, exist_ok=True)
    E, S = args.episodes_per_scenario, args.seed
    exps = set(args.experiments)
    summary: dict[str, Any] = {}

    # ---- pc_alpha: chosen without ground truth, on development episodes only ----
    if args.pc_alpha is not None:
        alpha_info = {"selected_pc_alpha": args.pc_alpha, "criterion": "fixed by --pc-alpha"}
    elif "alpha_select" in exps:
        logger.info("selecting pc_alpha on dev seed %d (%d episodes/scenario)", args.dev_seed, args.dev_episodes_per_scenario)
        alpha_info = select_alpha(args)
    else:
        alpha_info = {"selected_pc_alpha": 0.01, "criterion": "default (alpha_select not run)"}
    alpha = float(alpha_info["selected_pc_alpha"])
    write_json(alpha_info, out / "alpha_selection.json")
    logger.info("pc_alpha = %s (%s)", alpha, alpha_info["criterion"])

    base_cfg = PCMCIPlusConfig(test="parcorr", tau_min=0, tau_max=1, pc_alpha=alpha, fdr_method=args.fdr_method, seed=S)
    primary = ExperimentCell("primary", "pooled", ALL_SCENARIOS, E, S, pcmci=base_cfg, keep_details=True)

    cells: list[ExperimentCell] = []
    if "primary" in exps:
        cells.append(primary)
    if "scenario" in exps:
        cells += [replace(primary, experiment="scenario", label=s, scenarios=(s,), keep_details=False) for s in ALL_SCENARIOS]
    if "sample_size" in exps:
        for n in args.sample_sizes:
            for r in range(args.sample_size_replicates):
                cells.append(replace(primary, experiment="sample_size", label=f"n{n}_rep{r}", episodes_per_scenario=n,
                                     seed=5000 + 100 * n + r, keep_details=False))
    if "noise" in exps:
        cells += [replace(primary, experiment="noise", label=f"x{k:g}", noise_factor=k, keep_details=False)
                  for k in args.noise_factors]
    if "window" in exps:
        cells += [replace(primary, experiment="window", label=name, keep_details=False,
                          preprocessing=PreprocessingConfig(window=w)) for name, w in DEFAULT_WINDOWS.items()]
    if "alpha" in exps:
        cells += [replace(primary, experiment="alpha", label=f"alpha{a:g}_{fdr}", keep_details=False,
                          pcmci=replace(base_cfg, pc_alpha=a, fdr_method=fdr))
                  for a in sorted(set(args.alpha_candidates) | {alpha}) for fdr in ("fdr_bh", "none")]
    if "difference" in exps:
        cells.append(replace(primary, experiment="difference", label="first_difference", keep_details=False,
                             preprocessing=PreprocessingConfig(transform="first_difference")))
    if "latent" in exps:
        cells.append(replace(primary, experiment="latent_ablation", label="ORACLE_NO_MEASUREMENT_NOISE",
                             view="latent", keep_details=False))
    if "gpdc" in exps:
        w = PreprocessingConfig(window=tuple(args.gpdc_window))
        for r in range(args.gpdc_replicates):
            common = dict(scenarios=tuple(args.gpdc_scenarios), episodes_per_scenario=args.gpdc_episodes_per_scenario,
                          seed=S + r, preprocessing=w, keep_details=False)
            cells.append(replace(primary, experiment="gpdc", label=f"gpdc_rep{r}",
                                 pcmci=replace(base_cfg, test="gpdc", gpdc_max_samples=args.gpdc_max_samples), **common))
            cells.append(replace(primary, experiment="gpdc", label=f"parcorr_matched_rep{r}", **common))
    if "static" in exps:
        for n in args.static_episodes:
            for scen in [*[(s,) for s in ALL_SCENARIOS], ALL_SCENARIOS]:
                lab = scen[0] if len(scen) == 1 else "POOLED"
                for method, tiers in (("pc", True), ("pc", False), ("ges", False)):
                    cfg = StaticBaselineConfig(method=method, transition_step=args.transition_step,
                                               alpha=args.static_alpha, temporal_tiers=tiers)
                    tag = f"{method}{'_tiers' if tiers else ''}"
                    cells.append(ExperimentCell("static", f"{tag}_{lab}_n{n}", scen, n, S, method=method, static=cfg))
    stability_scen: list[str] = []
    if "stability" in exps:
        stability_scen = [s for s in ALL_SCENARIOS for _ in range(E)]
        for k, idx in enumerate(episode_resamples(stability_scen, args.stability_resamples,
                                                  args.stability_fraction, "subsample", seed=S)):
            cells.append(replace(primary, experiment="stability", label=f"resample{k:02d}",
                                 episode_indices=tuple(int(i) for i in idx), keep_details=False))

    # longest cells first so the pool stays busy
    weight = {"primary": 3, "sample_size": 2, "latent_ablation": 2, "gpdc": 2}
    order = sorted(range(len(cells)), key=lambda i: -(weight.get(cells[i].experiment, 1)
                                                       * cells[i].episodes_per_scenario * len(cells[i].scenarios)))
    logger.info("running %d cells on %d workers", len(cells), args.workers)
    outcomes_sorted = run_cells([cells[i] for i in order], args.workers, log=logger.info)
    outcomes: list[dict[str, Any]] = [None] * len(cells)  # type: ignore[list-item]
    for pos, i in enumerate(order):
        outcomes[i] = outcomes_sorted[pos]

    table = rows_frame(outcomes)
    table.drop(columns=[c for c in ("traceback",) if c in table], errors="ignore").to_csv(out / "all_cells.csv", index=False)
    failed = table[table["status"] != "ok"]
    if len(failed):
        logger.warning("%d cells failed: %s", len(failed), failed[["experiment", "label", "error"]].to_dict("records"))

    def save_table(experiment: str, name: str) -> None:
        sub = table[table["experiment"] == experiment]
        if len(sub):
            sub.drop(columns=[c for c in ("traceback",) if c in sub]).to_csv(out / name, index=False)

    for exp, name in (("scenario", "scenario_comparison.csv"), ("sample_size", "sample_size_sensitivity.csv"),
                      ("noise", "noise_sensitivity.csv"), ("window", "window_sensitivity.csv"),
                      ("alpha", "alpha_sensitivity.csv"), ("difference", "difference_sensitivity.csv"),
                      ("latent_ablation", "latent_ablation_ORACLE.csv"), ("gpdc", "method_comparison_gpdc.csv"),
                      ("static", "static_baselines.csv")):
        save_table(exp, name)

    ref = induced_reference()
    if "primary" in exps:
        po = next(o for c, o in zip(cells, outcomes, strict=True) if c.experiment == "primary")
        if po["row"]["status"] == "ok":
            result, ev = po["result"], po["evaluation"]
            save_result(result, out)
            ev["edge_table"].to_csv(out / "edge_evaluation.csv", index=False)
            pd.DataFrame(ev["lagged_by_lag"]).to_csv(out / "metrics_by_lag.csv", index=False)
            metrics = {k: v for k, v in ev.items() if k != "edge_table"}
            metrics["unpruned_pcmciplus_graph"] = {k: v for k, v in po["unpruned_evaluation"].items() if k != "edge_table"}
            write_json(metrics, out / "graph_metrics.json")
            write_json(result_to_dict(result), out / "discovered_graph.json")
            summary["primary"] = po["row"]

    if stability_scen:
        graphs = [o["graph"] for c, o in zip(cells, outcomes, strict=True)
                  if c.experiment == "stability" and o["row"]["status"] == "ok"]
        if graphs:
            st = annotate_stability_with_truth(edge_stability(graphs), set(ref.contemporaneous),
                                               {k: set(v) for k, v in ref.lagged.items()})
            st.insert(0, "n_resamples", len(graphs))
            st.to_csv(out / "edge_stability.csv", index=False)
            for lag in (0, 1):
                stability_matrix(st, DISCOVERY_VARIABLES, lag).to_csv(out / f"stability_matrix_lag{lag}.csv")
            summary["stability"] = {
                "n_resamples": len(graphs),
                "fraction": args.stability_fraction,
                "stable_edges": int((st.stability_class == "stable").sum()),
                "stable_true": int(((st.stability_class == "stable") & st.in_ground_truth).sum()),
                "unstable_edges": int((st.stability_class == "unstable").sum()),
                "unstable_true": int(((st.stability_class == "unstable") & st.in_ground_truth).sum()),
                "rare_edges": int((st.stability_class == "rare").sum()),
            }

    write_json({
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "total_wall_time_seconds": time.perf_counter() - t_start,
        "arguments": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        "primary_algorithm": "PCMCI+ (tigramite.pcmci.PCMCI.run_pcmciplus)",
        "conditional_independence_test": "ParCorr (analytic t-test); GPDC in the gpdc experiment",
        "pc_alpha": alpha_info,
        "fdr_method": args.fdr_method,
        "lag_configuration": {"tau_min": 0, "tau_max": 1},
        "variables": list(DISCOVERY_VARIABLES),
        "excluded_columns": ["failure_risk", "failure_event", "episode_id", "scenario", "timestep", "time_minutes"],
        "preprocessing": PreprocessingConfig().to_dict(),
        "seeds": {"evaluation": S, "development": args.dev_seed,
                  "sample_size": "5000 + 100 * n + replicate", "gpdc": f"{S} + replicate"},
        "time_steps_per_episode": 720,
        "input_data_provenance": "simulated with causaltwin.evaluation.sensitivity.generate_telemetry "
                                 "(Phase 1 DigitalTwin, observed view unless stated)",
        "environment": environment_info(),
        "cells": [cell_to_dict(c) | {"status": o["row"]["status"], "wall_time_s": o["row"].get("cell_wall_time_s"),
                                     "peak_rss_mb": o["row"].get("peak_rss_mb")}
                  for c, o in zip(cells, outcomes, strict=True)],
        "failed_cells": failed.drop(columns=[c for c in ("traceback",) if c in failed]).to_dict("records"),
    }, out / "run_metadata.json")
    write_json(summary, out / "summary.json")
    logger.info("benchmark finished in %.1f min; outputs in %s", (time.perf_counter() - t_start) / 60, out)


if __name__ == "__main__":
    main()
