#!/usr/bin/env python
"""Phase 3: interventional causal evidence experiment.

Order of work (estimation never sees the ground truth; evaluation runs last):

1. calibration -> low/high pulse levels (separate seed);
2. one-step pulse study for every source x scenario -> intervention-response tensor;
3. sustained action studies -> action effects, heterogeneity, sample-size sensitivity;
4. Phase 2 candidate audit and per-scenario edge votes (from saved Phase 2 outputs);
5. observational association versus intervention;
6. EVALUATION ONLY: reference validation of audit findings, reachability check,
   interval coverage against a larger independent run;
7. plots and metadata.

Examples:
    python scripts/run_causal_evidence.py                       # default experiment
    python scripts/run_causal_evidence.py --smoke               # quick check (few episodes)
    python scripts/run_causal_evidence.py --scenarios NORMAL_OPERATION COOLING_BLOCKAGE --episodes-per-scenario 10
"""

from __future__ import annotations

import argparse
import logging
import resource
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from causaltwin.estimation.action_catalog import ACTIONS
from causaltwin.estimation.association_analysis import (
    association_vs_intervention,
    correlation_vs_causation_report,
    observational_frame,
)
from causaltwin.estimation.config import (
    ASSOCIATION_PAIRS,
    SCENARIOS,
    ActionStudyConfig,
    AssociationConfig,
    CalibrationConfig,
    InferenceConfig,
    PulseStudyConfig,
    config_to_dict,
)
from causaltwin.estimation.edge_audit import (
    audit_candidates,
    load_candidates,
    per_scenario_edge_votes,
)
from causaltwin.estimation.effect_estimators import (
    action_effects_table,
    downstream_changes_table,
    pulse_response_table,
    sample_size_sensitivity,
    scenario_heterogeneity,
    summarise_response_matrix,
)
from causaltwin.estimation.response_studies import (
    calibrate_levels,
    run_action_study,
    run_pulse_study,
)
from causaltwin.estimation.serialization import (
    REQUIRED_OUTPUTS,
    model_specification_fingerprint,
    run_environment,
    write_csv,
    write_json,
)
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger("causaltwin.scripts.run_causal_evidence")

CURVE_PAIRS = (("coolant_command", "outlet_temperature"), ("outlet_temperature", "coolant_command"),
               ("operating_load", "heat_generation"), ("bearing_wear", "vibration"),
               ("blockage_index", "coolant_pressure"), ("vibration", "bearing_temperature"))
SAMPLE_SIZE_ACTIONS = ("CLEAN_EXCHANGER", "REDUCE_LOAD_065", "COOLANT_COMMAND_100")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--scenarios", nargs="+", default=list(SCENARIOS), choices=SCENARIOS)
    p.add_argument("--episodes-per-scenario", type=int, default=50, help="pulse study episodes per scenario")
    p.add_argument("--action-episodes", type=int, default=30, help="action study episodes per scenario")
    p.add_argument("--association-episodes", type=int, default=20)
    p.add_argument("--calibration-episodes", type=int, default=20)
    p.add_argument("--bootstrap-replicates", type=int, default=1000)
    p.add_argument("--pulse-seed", type=int, default=2026)
    p.add_argument("--action-seed", type=int, default=3030)
    p.add_argument("--calibration-seed", type=int, default=7001)
    p.add_argument("--bootstrap-seed", type=int, default=4040)
    p.add_argument("--materiality", type=float, default=0.02, help="min |standardized response| to call DETECTED")
    p.add_argument("--fdr-alpha", type=float, default=0.05)
    p.add_argument("--sample-sizes", type=int, nargs="+", default=[10, 20, 30, 50])
    p.add_argument("--reference-episodes", type=int, default=400,
                   help="episodes of the independent high-precision run for coverage (0 = skip)")
    p.add_argument("--phase2-dir", type=Path, default=REPO_ROOT / "docs" / "discovery_artifacts" / "benchmark_seed42_e50")
    p.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data" / "generated" / "causal_evidence")
    p.add_argument("--no-plots", action="store_true")
    p.add_argument("--smoke", action="store_true", help="tiny run: 6 pulse / 6 action episodes, 200 bootstraps")
    a = p.parse_args()
    if a.smoke:
        a.episodes_per_scenario, a.action_episodes, a.association_episodes = 6, 6, 4
        a.calibration_episodes, a.bootstrap_replicates, a.reference_episodes = 6, 200, 24
        a.sample_sizes = [3, 6]
    return a


def peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 1e6 if sys.platform == "darwin" else peak / 1e3


def main() -> None:
    args = parse_args()
    configure_logging("INFO", json_output=False)
    out: Path = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    started = datetime.now(tz=UTC)
    t0 = time.perf_counter()
    timings: dict[str, float] = {}
    scen = tuple(args.scenarios)

    inference = InferenceConfig(bootstrap_replicates=args.bootstrap_replicates, bootstrap_seed=args.bootstrap_seed,
                                fdr_alpha=args.fdr_alpha, materiality_threshold=args.materiality)
    cal = CalibrationConfig(seed=args.calibration_seed, episodes_per_scenario=args.calibration_episodes)
    pulse_cfg = PulseStudyConfig(seed=args.pulse_seed, episodes_per_scenario=args.episodes_per_scenario,
                                 scenarios=scen, calibration=cal)
    action_cfg = ActionStudyConfig(seed=args.action_seed, episodes_per_scenario=args.action_episodes, scenarios=scen)
    assoc_cfg = AssociationConfig(episodes_per_scenario=args.association_episodes,
                                  sustained_episodes_per_scenario=args.action_episodes)

    # 1-2. calibration and pulse study -------------------------------------------------
    t = time.perf_counter()
    levels = calibrate_levels(pulse_cfg.sources, pulse_cfg.responses, scen, cal)
    write_csv(levels, out / "intervention_levels.csv")
    pulse = run_pulse_study(pulse_cfg, levels)
    timings["pulse_simulation_s"] = pulse.runtime_seconds
    logger.info("pulse study: %.1f s, pairing max pre-onset diff %s, skipped %d", pulse.runtime_seconds,
                pulse.pairing_max_pre_onset_diff, len(pulse.skipped))
    responses = pulse_response_table(pulse, inference)
    write_csv(responses, out / "interventional_response_matrix.csv")
    timings["pulse_total_s"] = time.perf_counter() - t
    matrix_summary = {v: summarise_response_matrix(responses, v) for v in pulse_cfg.views}

    # 3. action studies ------------------------------------------------------------------
    t = time.perf_counter()
    runs = [run_action_study(s, a.action_id, action_cfg) for s in scen for a in ACTIONS]
    window = (action_cfg.evaluation_start, action_cfg.evaluation_end)
    effects, per_episode = action_effects_table(runs, inference, window)
    write_csv(effects, out / "action_effects.csv")
    write_csv(per_episode, out / "action_effects_per_episode.csv")
    write_csv(downstream_changes_table(runs, inference), out / "action_downstream_changes.csv")
    hetero = scenario_heterogeneity(effects)
    write_csv(hetero, out / "scenario_heterogeneity.csv")
    timings["actions_s"] = time.perf_counter() - t

    t = time.perf_counter()
    n_max = max(args.sample_sizes)
    ss_runs = [run_action_study(s, aid, action_cfg, n_episodes=n_max) for s in scen for aid in SAMPLE_SIZE_ACTIONS]
    ss = sample_size_sensitivity(pd.concat([r.per_episode for r in ss_runs], ignore_index=True), args.sample_sizes,
                                 inference)
    write_csv(ss, out / "sample_size_sensitivity.csv")
    timings["sample_size_s"] = time.perf_counter() - t

    # bootstrap intervals + reproducibility
    boot_cols = ["ci95_low", "ci95_high", "bootstrap_ci95_low", "bootstrap_ci95_high"]
    b_pulse = responses[responses["view"] == "latent"][
        ["scenario", "source", "target", "horizon", "effect_mean", *boot_cols, "effect_se", "bootstrap_se"]
    ].assign(quantity="pulse_total_response_latent")
    b_act = effects[["scenario", "action_id", "absolute_risk_reduction", *boot_cols, "std_error", "bootstrap_se",
                     "rrr_bootstrap_ci95_low", "rrr_bootstrap_ci95_high"]].assign(quantity="action_risk_reduction")
    boot = pd.concat([b_pulse, b_act], ignore_index=True)
    boot["bootstrap_replicates"] = inference.bootstrap_replicates
    boot["bootstrap_seed"] = inference.bootstrap_seed
    boot["resampling_unit"] = "episode (paired arms resampled together)"
    write_csv(boot, out / "bootstrap_intervals.csv")
    eff_again, _ = action_effects_table(runs, inference, window)
    eff_other, _ = action_effects_table(runs, replace(inference, bootstrap_seed=inference.bootstrap_seed + 1), window)
    cols = ["bootstrap_ci95_low", "bootstrap_ci95_high"]
    boot_repro = {
        "same_seed_max_abs_difference": float((effects[cols] - eff_again[cols]).abs().max().max()),
        "different_seed_max_abs_difference": float((effects[cols] - eff_other[cols]).abs().max().max()),
        "different_seed_median_rel_difference_of_width": float(
            ((eff_other["bootstrap_ci95_high"] - eff_other["bootstrap_ci95_low"])
             / (effects["bootstrap_ci95_high"] - effects["bootstrap_ci95_low"]) - 1).abs().median()),
    }

    # 4. candidate audit (Phase 2 discovery outputs only) ---------------------------------
    t = time.perf_counter()
    candidates = load_candidates(args.phase2_dir)
    audit, audit_by_scenario = audit_candidates(candidates, responses, "latent", inference)
    write_csv(audit, out / "candidate_edge_audit.csv")
    write_csv(audit_by_scenario, out / "candidate_edge_audit_by_scenario.csv")
    votes = per_scenario_edge_votes(candidates, audit, audit_by_scenario)
    write_csv(votes, out / "per_scenario_edge_votes.csv")
    timings["audit_s"] = time.perf_counter() - t

    # 5. association versus intervention -----------------------------------------------
    t = time.perf_counter()
    observed = observational_frame(scen, assoc_cfg)
    assoc = association_vs_intervention(observed, responses, levels, ASSOCIATION_PAIRS, assoc_cfg, inference)
    write_csv(assoc, out / "association_vs_intervention.csv")
    (out / "correlation_vs_causation.md").write_text(correlation_vs_causation_report(assoc), encoding="utf-8")
    timings["association_s"] = time.perf_counter() - t

    # 6. EVALUATION ONLY ---------------------------------------------------------------
    t = time.perf_counter()
    from causaltwin.evaluation.effect_metrics import interval_coverage
    from causaltwin.evaluation.intervention_validation import (
        annotate_audit,
        audit_summary,
        reachability_confusion,
        tensor_reachability_check,
    )

    annotated = annotate_audit(audit)
    write_csv(annotated, out / "candidate_edge_audit_reference_validation.csv")
    evaluation = {"audit_vs_reference": audit_summary(annotated),
                  "tensor_reachability": {v: reachability_confusion(tensor_reachability_check(responses, v))
                                          for v in pulse_cfg.views}}
    if args.reference_episodes > 0:
        ref_cfg = replace(pulse_cfg, seed=args.pulse_seed + 1000, episodes_per_scenario=args.reference_episodes,
                          views=("latent",))
        ref = pulse_response_table(run_pulse_study(ref_cfg, levels), replace(inference, bootstrap_replicates=100))
        evaluation["interval_coverage"] = interval_coverage(responses[responses["view"] == "latent"], ref)
    write_json(evaluation, out / "evaluation_summary.json")
    timings["evaluation_s"] = time.perf_counter() - t

    # 7. plots, summary, metadata ---------------------------------------------------------
    plots: list[str] = []
    if not args.no_plots:
        from causaltwin.estimation import plots as P

        plots = [str(P.response_heatmap(responses, out / "plot_response_heatmap.png").name),
                 str(P.action_effects_plot(effects, out / "plot_action_effects.png").name),
                 str(P.pulse_curves(responses, CURVE_PAIRS, out / "plot_pulse_curves.png").name),
                 str(P.correlation_vs_intervention_plot(assoc, out / "plot_correlation_vs_intervention.png").name)]

    write_json({"response_matrix": matrix_summary,
                "pairing_max_pre_onset_difference": pulse.pairing_max_pre_onset_diff,
                "skipped_sources": pulse.skipped,
                "candidate_classifications": audit["classification"].value_counts().to_dict(),
                "action_heterogeneity": hetero[["action_id", "pooled_ate_risk_reduction", "n_scenarios_helps",
                                                "n_scenarios_harms", "worst_case_scenario",
                                                "worst_case_risk_reduction"]].to_dict(orient="records"),
                "bootstrap_reproducibility": boot_repro},
               out / "interventional_response_summary.json")

    timings["total_s"] = time.perf_counter() - t0
    write_json({
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "arguments": vars(args),
        "seeds": {"calibration": cal.seed, "pulse": pulse_cfg.seed, "actions": action_cfg.seed,
                  "association_observational": assoc_cfg.seed, "association_sustained": assoc_cfg.sustained_seed,
                  "bootstrap": inference.bootstrap_seed,
                  "coverage_reference_pulse": args.pulse_seed + 1000 if args.reference_episodes else None},
        "episodes_per_scenario": {"pulse": pulse_cfg.episodes_per_scenario, "actions": action_cfg.episodes_per_scenario,
                                  "calibration": cal.episodes_per_scenario,
                                  "association_observational": assoc_cfg.episodes_per_scenario,
                                  "association_sustained": assoc_cfg.sustained_episodes_per_scenario,
                                  "coverage_reference": args.reference_episodes},
        "episode_duration_steps": pulse_cfg.n_steps, "step_minutes": 1,
        "pulse": {"onset": pulse_cfg.onset, "duration_steps": pulse_cfg.duration, "horizons": list(pulse_cfg.horizons),
                  "levels": f"scenario-specific observed q{cal.low_quantile:g}/q{cal.high_quantile:g} of calibration data"},
        "actions": {"onset": action_cfg.onset, "duration": "until episode end",
                    "evaluation_window": list(window),
                    "templates": [{"action_id": a.action_id, "variable": a.variable, "value": a.value,
                                   "semantics": a.semantics} for a in ACTIONS]},
        "treatment_levels": levels[levels["is_source"]][["scenario", "variable", "low", "high", "status"]]
        .to_dict(orient="records"),
        "inference": config_to_dict(inference),
        "confidence_level": inference.confidence,
        "bootstrap_replicates": inference.bootstrap_replicates,
        "response_horizons": list(pulse_cfg.horizons),
        "source_variables": list(pulse_cfg.sources),
        "response_variables": list(pulse_cfg.responses),
        "scenarios": list(scen),
        "data_views": {"interventional_response_matrix.csv": "latent and observed rows, column 'view'",
                       "action_effects*.csv": "latent failure_risk", "candidate_edge_audit.csv": "latent",
                       "association_vs_intervention.csv": "observational stats: observed; effects: latent",
                       "intervention_levels.csv": "observed calibration telemetry"},
        "input_data_provenance": {"simulator": "causaltwin.simulator (Phase 1 SCM), generated in this run",
                                  "phase2_candidates": str(args.phase2_dir.relative_to(REPO_ROOT))
                                  if args.phase2_dir.is_relative_to(REPO_ROOT) else str(args.phase2_dir),
                                  "scenario_votes_available": bool(candidates["scenario_votes_available"].iloc[0])},
        "model_specification": model_specification_fingerprint(),
        "environment": run_environment(),
        "runtime_seconds": timings,
        "peak_rss_mb": round(peak_rss_mb(), 1),
        "plots": plots,
        "uncertainty_statement": ("Intervals reflect Monte Carlo variation across simulated episodes only. They do "
                                  "not cover uncertainty in the structural equations, parameters, omitted variables "
                                  "or real-world model misspecification."),
        "validity_statement": ("All effects are properties of the synthetic structural causal model, not evidence "
                               "about a physical compressor."),
    }, out / "run_metadata.json")
    missing = [f for f in REQUIRED_OUTPUTS if not (out / f).exists()]
    if missing:
        raise SystemExit(f"missing outputs: {missing}")
    logger.info("done in %.1f s (peak RSS %.0f MB); outputs in %s", timings["total_s"], peak_rss_mb(), out)


if __name__ == "__main__":
    main()
