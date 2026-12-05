#!/usr/bin/env python
"""Phase 4: scenario-aware intervention recommendation and optimisation.

Steps: load and validate the Phase 3 evidence package; run independent screening
experiments for all seven actions in all five scenarios; flag combinations by
pre-declared reliability diagnostics; run independent confirmation experiments
for the flagged ones; build the optimisation package; decide for every known
scenario, every robust scenario set and every operator-supplied weighting;
write rankings, feasibility, model-alarm warnings, Pareto results (only with an
operator cost profile), decision traces, plots and metadata.

    python scripts/run_optimizer.py \\
        --phase3-dir docs/causal_evidence_artifacts --out-dir data/generated/optimization \\
        --screen-episodes 100 --confirmation-episodes 400 --seed 9090

Scenario probabilities, costs and hard limits are never defaulted: pass them
explicitly (``--weights``/``--weights-source``, ``--cost-profile``, ``--hard-limits``).
"""

from __future__ import annotations

import argparse
import itertools
import json
import logging
import resource
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from causaltwin.estimation.config import SCENARIOS
from causaltwin.optimization import plots
from causaltwin.optimization.action_evaluation import (
    replication_against_phase3,
    run_experiments,
)
from causaltwin.optimization.config import (
    ACTION_IDS,
    MODEL_REFERENCES,
    SEARCH_SCOPE_STATEMENT,
    VALIDITY_STATEMENT,
    DecisionPolicy,
    ExperimentConfig,
    ReliabilityThresholds,
)
from causaltwin.optimization.evidence_loader import (
    load_optimization_package,
    load_phase3_evidence,
    supporting_evidence,
)
from causaltwin.optimization.recommendation_engine import recommend
from causaltwin.optimization.risk_constraints import model_alarm_warnings
from causaltwin.optimization.scenario_policy import STATUS_RULES
from causaltwin.optimization.schemas import (
    CostProfile,
    DecisionRequest,
    HardLimit,
    ScenarioSpec,
)
from causaltwin.optimization.serialization import (
    CONFIRMATORY_COLUMNS,
    REQUIRED_OUTPUTS,
    decision_ranking_rows,
    decision_summary,
    model_specification_fingerprint,
    run_environment,
    write_csv,
    write_json,
)
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger("causaltwin.scripts.run_optimizer")


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def parse_weights(text: str) -> dict[str, float]:
    out = {}
    for part in text.split(","):
        k, _, v = part.partition("=")
        out[k.strip()] = float(v)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--phase3-dir", type=Path, default=REPO_ROOT / "docs" / "causal_evidence_artifacts")
    p.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data" / "generated" / "optimization")
    p.add_argument("--screen-episodes", type=int, default=100)
    p.add_argument("--confirmation-episodes", type=int, default=400)
    p.add_argument("--seed", type=int, default=9090, help="screening seed")
    p.add_argument("--confirmation-seed", type=int, default=9191)
    p.add_argument("--bootstrap-seed", type=int, default=9292)
    p.add_argument("--bootstrap-replicates", type=int, default=2000)
    p.add_argument("--no-confirmation", action="store_true", help="skip confirmation (flagged estimates stay "
                                                                    "CONFIRMATION_REQUIRED)")
    p.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    # reliability thresholds (pre-declared)
    th0 = ReliabilityThresholds()
    p.add_argument("--min-episodes", type=int, default=th0.min_episodes)
    p.add_argument("--heavy-tail-kurtosis", type=float, default=th0.heavy_tail_excess_kurtosis)
    p.add_argument("--heavy-tail-skewness", type=float, default=th0.heavy_tail_abs_skewness)
    p.add_argument("--zero-inflation", type=float, default=th0.zero_inflation_fraction)
    p.add_argument("--max-disagreement-se", type=float, default=th0.max_t_bootstrap_disagreement_se)
    p.add_argument("--wide-interval", type=float, default=th0.wide_interval_width)
    p.add_argument("--min-documented-coverage", type=float, default=th0.min_documented_coverage)
    # decision policy
    pol0 = DecisionPolicy()
    p.add_argument("--materiality", type=float, default=pol0.materiality_risk_reduction)
    p.add_argument("--inflation", type=float, default=pol0.reduced_reliability_inflation)
    # operator inputs (no defaults stand in for real-world facts)
    p.add_argument("--robust-set", action="append", default=None,
                   help="comma-separated plausible scenarios (repeatable). Default: all five, and every pair.")
    p.add_argument("--weights", action="append", default=[],
                   help="operator probabilities, e.g. COOLING_BLOCKAGE=0.6,PUMP_DEGRADATION=0.4 (repeatable)")
    p.add_argument("--weights-source", default=None, help="who/what supplied --weights (required with --weights)")
    p.add_argument("--cost-profile", type=Path, default=None, help="operator cost profile JSON")
    p.add_argument("--hard-limits", type=Path, default=None, help="operator hard limits JSON (list of limits)")
    p.add_argument("--no-plots", action="store_true")
    a = p.parse_args()
    configure_logging("INFO", json_output=False)
    if a.weights and not a.weights_source:
        p.error("--weights requires --weights-source")

    started = datetime.now(UTC)
    t0 = time.perf_counter()
    out = a.out_dir
    out.mkdir(parents=True, exist_ok=True)
    cfg = ExperimentConfig(screening_seed=a.seed, screening_episodes=a.screen_episodes,
                           confirmation_seed=a.confirmation_seed, confirmation_episodes=a.confirmation_episodes,
                           bootstrap_seed=a.bootstrap_seed, bootstrap_replicates=a.bootstrap_replicates,
                           scenarios=tuple(a.scenarios), run_confirmation=not a.no_confirmation)
    th = ReliabilityThresholds(min_episodes=a.min_episodes, heavy_tail_excess_kurtosis=a.heavy_tail_kurtosis,
                               heavy_tail_abs_skewness=a.heavy_tail_skewness, zero_inflation_fraction=a.zero_inflation,
                               max_t_bootstrap_disagreement_se=a.max_disagreement_se,
                               wide_interval_width=a.wide_interval, min_documented_coverage=a.min_documented_coverage)
    policy = DecisionPolicy(materiality_risk_reduction=a.materiality, reduced_reliability_inflation=a.inflation)
    limits = tuple(HardLimit(**d) for d in json.loads(a.hard_limits.read_text())) if a.hard_limits else ()
    cost = CostProfile.from_dict(json.loads(a.cost_profile.read_text())) if a.cost_profile else None

    # 1-2. Phase 3 evidence
    ev = load_phase3_evidence(a.phase3_dir)
    logger.info("Phase 3 evidence validated: %s", _rel(a.phase3_dir))

    # 3-7. independent screening + confirmation
    res = run_experiments(cfg, th, policy, log=logger.info)
    logger.info("experiments: %s", {k: round(v, 1) if isinstance(v, float) else v for k, v in res.timings.items()})
    diag = res.diagnostics
    write_csv(diag, out / "action_reliability_diagnostics.csv")
    write_csv(diag[list(CONFIRMATORY_COLUMNS)], out / "action_effects_confirmatory.csv")
    write_csv(res.per_episode, out / "action_effects_confirmatory_per_episode.csv")
    write_csv(res.screening_per_episode, out / "action_effects_screening_per_episode.csv")
    write_csv(res.variable_effects, out / "action_variable_effects.csv")
    repl = replication_against_phase3(diag, ev.action_effects)
    write_csv(repl, out / "replication_vs_phase3.csv")

    sup = supporting_evidence(ev)
    p3 = ev.action_effects[ev.action_effects["scenario"] != "POOLED"]
    for aid in ACTION_IDS:
        sup[aid]["phase3_exploratory_estimates"] = {
            r.scenario: {"n_episodes": int(r.n_episodes), "seed": ev.metadata["seeds"]["actions"],
                         "absolute_risk_reduction": float(r.absolute_risk_reduction),
                         "ci95": [float(r.ci95_low), float(r.ci95_high)],
                         "bootstrap_ci95": [float(r.bootstrap_ci95_low), float(r.bootstrap_ci95_high)],
                         "role": "exploratory (not used for the decision)"}
            for r in p3[p3["action_id"] == aid].itertuples(index=False)}
    write_json(sup, out / "supporting_evidence.json")

    meta = {
        "run_id": started.strftime("%Y%m%dT%H%M%SZ"), "started_at": started.isoformat(),
        "seeds": {"screening": cfg.screening_seed, "confirmation": cfg.confirmation_seed,
                  "bootstrap": cfg.bootstrap_seed, "chunk_seeds": res.seeds},
        "episodes": {"screening": cfg.screening_episodes, "confirmation": cfg.confirmation_episodes},
        "bootstrap_replicates": cfg.bootstrap_replicates,
        "phase3_evidence": {"directory": _rel(a.phase3_dir), **{k: v for k, v in ev.provenance().items()
                                                                 if k != "directory"}},
        "optimization_configuration": {"experiment": asdict(cfg), "reliability_thresholds": asdict(th),
                                       "decision_policy": asdict(policy), "status_rules": STATUS_RULES},
        "model_references": [asdict(r) for r in MODEL_REFERENCES],
        "model_specification": model_specification_fingerprint(),
        "validity_statement": VALIDITY_STATEMENT, "search_scope": SEARCH_SCOPE_STATEMENT,
    }
    write_json(meta, out / "run_metadata.json")
    pkg = load_optimization_package(out)  # round-trip validation of what the API will read

    # 8-12. decisions
    decisions, summaries, by_scen, robust_rows, weighted_rows, feas = [], [], [], [], [], []
    base_req = {"hard_limits": limits, "cost_profile": cost}
    for s in cfg.scenarios:
        d = recommend(pkg, DecisionRequest(ScenarioSpec.known(s), **base_req), policy)
        label = f"known:{s}"
        decisions.append({"request": label, **d})
        summaries.append(decision_summary(d, label))
        by_scen += decision_ranking_rows(d, label)
        for alt in d["ranking"]:
            r = pkg.row(s, alt["action_id"])
            feas.append({"scenario": s, "action_id": alt["action_id"], "status": alt["status"],
                         "mean_risk_reduction": r["mean_risk_reduction"], "conservative_lower": r["conservative_lower"],
                         "conservative_upper": r["conservative_upper"], "reliability": r["reliability"],
                         "hard_limits_configured": bool(limits),
                         "hard_limits_satisfied": alt["action_id"] not in d["hard_constraints"]["rejected_actions"],
                         "model_warning_codes": ";".join(sorted({w["code"] for w in d["all_model_warnings"]
                                                                 if w["action_id"] == alt["action_id"]})),
                         "rule": alt["rule"]})
    sets = [x.split(",") for x in a.robust_set] if a.robust_set else (
        [list(cfg.scenarios)] + [list(c) for c in itertools.combinations(cfg.scenarios, 2)])
    for S in sets:
        d = recommend(pkg, DecisionRequest(ScenarioSpec.robust(S), **base_req), policy)
        label = "robust:" + ";".join(S)
        decisions.append({"request": label, **d})
        summaries.append(decision_summary(d, label))
        robust_rows += decision_ranking_rows(d, label)
    for w in a.weights:
        probs = parse_weights(w)
        d = recommend(pkg, DecisionRequest(ScenarioSpec.weighted(probs, a.weights_source), **base_req), policy)
        label = "weighted:" + ";".join(f"{k}={v:g}" for k, v in probs.items())
        decisions.append({"request": label, **d})
        summaries.append(decision_summary(d, label))
        weighted_rows += decision_ranking_rows(d, label)

    rank_cols = list(decision_ranking_rows(decisions[0], "x")[0])
    write_csv(pd.DataFrame(by_scen, columns=rank_cols), out / "action_rankings_by_scenario.csv")
    write_csv(pd.DataFrame(robust_rows, columns=rank_cols), out / "robust_action_rankings.csv")
    write_csv(pd.DataFrame(weighted_rows, columns=rank_cols), out / "weighted_action_rankings.csv")
    write_csv(pd.DataFrame(feas), out / "action_feasibility.csv")
    warnings = model_alarm_warnings(pkg.variable_effects)
    write_csv(warnings, out / "model_alarm_warnings.csv")
    pareto_rows = [{"request": d["request"], **pt} for d in decisions if d["pareto"]["available"]
                   for pt in d["pareto"]["points"]]
    write_csv(pd.DataFrame(pareto_rows, columns=["request", "action_id", "conservative_risk_benefit", "pareto_optimal",
                                                 "dominated_by"]) if not pareto_rows else pd.DataFrame(pareto_rows),
              out / "pareto_front.csv")
    write_json(summaries, out / "recommendations.json")
    write_json(decisions, out / "recommendation_traces.json")

    # 13. plots
    plot_files = []
    if not a.no_plots:
        cells = pd.DataFrame(feas).merge(pkg.diagnostics[["scenario", "action_id", "decision_lower", "decision_upper"]],
                                         on=["scenario", "action_id"])
        plot_files.append(plots.scenario_rankings_plot(cells, out / "plot_scenario_rankings.png"))
        plot_files.append(plots.uncertainty_plot(pkg.diagnostics, out / "plot_risk_reduction_uncertainty.png"))
        plot_files.append(plots.scenario_action_heatmap(cells, out / "plot_scenario_action_heatmap.png"))
        plot_files.append(plots.robust_plot(pd.DataFrame(robust_rows), out / "plot_robust_min_benefit.png"))
        first_pareto = next((d for d in decisions if d["pareto"]["available"]), None)
        if first_pareto:
            f = first_pareto["pareto"]["objectives"]["minimise"][0]
            plot_files.append(plots.pareto_plot(first_pareto["pareto"]["points"], f,
                                                first_pareto["pareto"]["units"][f], out / "plot_pareto.png"))

    # 14. summary + metadata
    rt = time.perf_counter() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024 if sys.platform == "darwin" else 1024)
    summary = {
        "decisions": {s["request"]: {"decision": s["decision"], "selected_action": s["selected_action"],
                                     "decision_lower_bound": s["decision_lower_bound"]} for s in summaries},
        "reliability_counts": diag["reliability"].value_counts().to_dict(),
        "combinations_confirmed": int(diag["confirmation_run"].sum()),
        "combinations_total": len(diag),
        "replication_vs_phase3": {"same_sign": int(repl["same_sign"].sum()),
                                  "final_mean_inside_phase3_envelope": int(repl["final_mean_inside_phase3_envelope"].sum()),
                                  "envelopes_overlap": int(repl["envelopes_overlap"].sum()), "total": len(repl)},
        "model_alarm_warnings": len(warnings),
        "cost_optimization_available": any(d["cost_optimization_available"] for d in decisions),
        "pareto_available": bool(pareto_rows),
        "weighted_requests": len(a.weights),
        "weighted_note": None if a.weights else "no operator scenario probabilities supplied; weighted mode not run",
        "hard_limits_configured": len(limits),
        "runtime_seconds": round(rt, 1), "peak_rss_mb": round(rss, 1),
        "validity_statement": VALIDITY_STATEMENT,
    }
    write_json(summary, out / "optimization_summary.json")
    meta.update({
        "finished_at": datetime.now(UTC).isoformat(),
        "arguments": {k: (_rel(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
        "scenario_modes": {"known": list(cfg.scenarios), "robust_sets": sets,
                           "weighted": [{"probabilities": parse_weights(w), "source": a.weights_source}
                                        for w in a.weights]},
        "cost_profile": None if cost is None else {"source": cost.source, "file": _rel(a.cost_profile)},
        "hard_limits": [asdict(x) for x in limits],
        "runtime_seconds": {"total": round(rt, 1), **{k: round(v, 2) if isinstance(v, float) else v
                                                       for k, v in res.timings.items()}},
        "peak_rss_mb": round(rss, 1), "environment": run_environment(),
        "plots": [p.name for p in plot_files], "outputs": list(REQUIRED_OUTPUTS),
    })
    write_json(meta, out / "run_metadata.json")
    missing = [f for f in REQUIRED_OUTPUTS if not (out / f).is_file()]
    if missing:
        raise SystemExit(f"missing outputs: {missing}")
    logger.info("done in %.1f s (peak RSS %.0f MB); outputs in %s", rt, rss, _rel(out))
    for s in summaries:
        logger.info("%-60s %-27s %s", s["request"][:60], s["decision"], s["selected_action"])


if __name__ == "__main__":
    main()
