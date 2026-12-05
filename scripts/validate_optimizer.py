#!/usr/bin/env python
"""Offline validation of a Phase 4 optimization package (EVALUATION ONLY).

Re-runs every action in every scenario with a large independent reference
experiment (new seed), then scores the saved decisions and intervals against
it, and checks the causal pathway of each action in the synthetic ground-truth
graph. Nothing here is fed back to the decision engine.

    python scripts/validate_optimizer.py --package-dir data/generated/optimization --reference-episodes 1000
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

from causaltwin.evaluation.optimization_metrics import interval_coverage
from causaltwin.evaluation.recommendation_validation import (
    causal_pathways,
    reference_effects,
    score_decisions,
    score_rejections,
)
from causaltwin.optimization.config import ACTION_IDS, ExperimentConfig
from causaltwin.optimization.evidence_loader import load_optimization_package
from causaltwin.optimization.serialization import write_csv, write_json
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger("causaltwin.scripts.validate_optimizer")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--package-dir", type=Path, default=REPO_ROOT / "data" / "generated" / "optimization")
    p.add_argument("--reference-episodes", type=int, default=1000)
    p.add_argument("--reference-seed", type=int, default=9393)
    a = p.parse_args()
    configure_logging("INFO", json_output=False)
    t0 = time.perf_counter()
    pkg = load_optimization_package(a.package_dir)
    decisions = json.loads((a.package_dir / "recommendation_traces.json").read_text())
    used = {pkg.metadata["seeds"]["screening"], pkg.metadata["seeds"]["confirmation"]}
    if a.reference_seed in used:
        raise SystemExit("the reference seed must differ from the screening and confirmation seeds")
    cfg = ExperimentConfig(screening_seed=8080, confirmation_seed=8181, bootstrap_seed=8282)  # chunking only
    ref = reference_effects(pkg.scenarios, ACTION_IDS, a.reference_seed, a.reference_episodes, cfg)
    out = a.package_dir / "validation"
    write_csv(ref, out / "reference_action_effects.csv")
    cov = interval_coverage(pkg.diagnostics, ref)
    write_csv(cov.pop("cells"), out / "interval_coverage_cells.csv")
    scored = score_decisions(decisions, ref)
    write_csv(scored, out / "decision_scores.csv")
    rej = score_rejections(decisions, ref)
    write_csv(rej, out / "status_vs_reference.csv")
    paths = causal_pathways()
    write_csv(paths, out / "causal_pathways.csv")
    sel = scored[scored["selected_beneficial_in_all_scenarios"].notna()]
    harm = rej[rej["status"] == "REJECTED_HARMFUL"]
    summary = {
        "reference": {"seed": a.reference_seed, "episodes_per_combination": a.reference_episodes},
        "interval_coverage": cov,
        "decisions": {"total": len(scored), "with_selected_action": len(sel),
                      "selected_beneficial_in_all_scenarios": int(sel["selected_beneficial_in_all_scenarios"].sum()),
                      "max_regret": float(scored["regret"].max()), "mean_regret": float(scored["regret"].mean()),
                      "decisions_with_regret_above_0.01": scored.loc[scored["regret"] > 0.01, "request"].tolist()},
        "harmful_rejections": {"total": len(harm),
                               "reference_confirms_harm": int(harm["reference_sign_agrees_with_rejection"].sum())},
        "causal_pathways": {"actions_with_direct_edge_to_failure_risk": int(paths["direct_parent_of_failure_risk"].sum()),
                            "actions_with_directed_path": int(paths["directed_path_to_failure_risk"].sum())},
        "runtime_seconds": round(time.perf_counter() - t0, 1),
        "note": "evaluation only; uses an independent reference simulation and the synthetic ground-truth graph",
    }
    write_json(summary, out / "validation_summary.json")
    logger.info("validation done in %.1f s; outputs in %s", summary["runtime_seconds"], out)
    logger.info("%s", json.dumps({k: v for k, v in summary.items() if k != "interval_coverage"}, indent=1))
    logger.info("coverage overall: %s", cov["overall"])


if __name__ == "__main__":
    main()
