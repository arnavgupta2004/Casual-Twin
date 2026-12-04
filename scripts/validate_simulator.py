#!/usr/bin/env python
"""Scientific validation report for the CausalTwin digital twin.

Produces, from freshly simulated data:
  1. scenario-wise failure-risk distributions and failure-event frequency,
  2. variable ranges and distributions,
  3. a pooled correlation matrix (DESCRIPTIVE ONLY),
  4. observational association versus interventional effect for every
     ground-truth edge and for selected non-causal pairs,
  5. intervention-induced risk changes for a standard candidate set.

Example:
    python scripts/validate_simulator.py --episodes-per-scenario 20 --seed 7
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from causaltwin.data.validation import (
    correlation_matrix,
    scenario_risk_summary,
    validate_telemetry,
    variable_summary,
)
from causaltwin.simulator.digital_twin import DigitalTwin
from causaltwin.simulator.do_operator import Intervention
from causaltwin.simulator.dynamics import EpisodeBatch, stack_episodes
from causaltwin.simulator.episodes import build_batch
from causaltwin.simulator.graph import contemporaneous_edges, descendants
from causaltwin.simulator.interventions import compare_interventions
from causaltwin.simulator.scenarios import ScenarioName
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger("causaltwin.scripts.validate")

# Pairs that are correlated in observational data but where the first variable has
# no causal effect on the second (or the sign differs) -- used to show why
# correlation is not causation in this system.
CONTRAST_PAIRS: tuple[tuple[str, str], ...] = (
    ("coolant_command", "outlet_temperature"),
    ("coolant_pressure", "outlet_temperature"),
    ("outlet_temperature", "coolant_command"),
    ("vibration", "bearing_temperature"),
    ("motor_current", "vibration"),
    ("coolant_pressure", "failure_risk"),
)

CANDIDATES: dict[str, list[Intervention]] = {
    "coolant_command=0.9": [Intervention("coolant_command", 0.9, 360)],
    "coolant_command=1.0": [Intervention("coolant_command", 1.0, 360)],
    "operating_load=0.65": [Intervention("operating_load", 0.65, 360)],
    "operating_load=0.50": [Intervention("operating_load", 0.50, 360)],
    "clean_exchanger (blockage_index=0.03)": [Intervention("blockage_index", 0.03, 360)],
    "replace_pump (pump_efficiency=0.95)": [Intervention("pump_efficiency", 0.95, 360)],
    "replace_bearing (bearing_wear=0.05)": [Intervention("bearing_wear", 0.05, 360)],
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--episodes-per-scenario", type=int, default=20)
    parser.add_argument("--steps", type=int, default=720)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data" / "generated" / "validation")
    parser.add_argument("--report", type=Path, default=REPO_ROOT / "docs" / "validation_report.md")
    return parser.parse_args()


def pooled_batch(n_per_scenario: int, seed: int, steps: int) -> EpisodeBatch:
    """One batch mixing all scenarios (mechanisms are shared, only contexts differ)."""
    parts = [build_batch(s, n_per_scenario, seed, steps) for s in ScenarioName]
    ids = [i for b in parts for i in b.episode_ids]
    contexts = [c for b in parts for c in b.contexts]
    noises = [{k: v[:, j] for k, v in b.noise.items()} for b in parts for j in range(b.n_episodes)]
    return stack_episodes(ids, contexts, noises)


def observational_vs_interventional(
    twin: DigitalTwin, batch: EpisodeBatch, observed: pd.DataFrame, pairs: list[tuple[str, str, str]]
) -> pd.DataFrame:
    """Compare the observational slope with the paired interventional (total) effect.

    The interventional effect of ``X`` on ``Y`` is
    ``(E[Y | do(X = q75)] - E[Y | do(X = q25)]) / (q75 - q25)``, where the
    quantiles come from the observed distribution of ``X`` and both arms share
    every exogenous noise draw. It is evaluated after a 60-step settling period.
    """
    cache: dict[tuple[str, float], dict[str, float]] = {}

    def mean_under(var: str, value: float) -> dict[str, float]:
        key = (var, value)
        if key not in cache:
            res = twin.simulate(batch, [Intervention(var, value, 0)])
            cache[key] = {name: float(arr[60:].mean()) for name, arr in res.latent.items()}
        return cache[key]

    rows = []
    for source, target, kind in pairs:
        x, y = observed[source].to_numpy(), observed[target].to_numpy()
        q25, q75 = (float(v) for v in np.quantile(x, [0.25, 0.75]))
        if q75 - q25 < 1e-9:
            continue
        lo, hi = mean_under(source, round(q25, 6)), mean_under(source, round(q75, 6))
        effect = (hi[target] - lo[target]) / (q75 - q25)
        slope = float(stats.linregress(x, y).slope)
        rows.append(
            {
                "source": source,
                "target": target,
                "relation": kind,
                "target_is_descendant": target in descendants(source),
                "spearman_rho": float(stats.spearmanr(x, y).statistic),
                "observational_slope": slope,
                "interventional_effect": effect,
                "sign_agrees": bool(np.sign(slope) == np.sign(effect)) if abs(effect) > 1e-12 else None,
            }
        )
    return pd.DataFrame(rows)


def to_markdown(frame: pd.DataFrame, floatfmt: str = ".4g") -> str:
    """Minimal Markdown table renderer (avoids an optional tabulate dependency)."""
    cols = list(frame.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "---|" * len(cols)]
    for _, row in frame.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if isinstance(v, float | np.floating):
                cells.append("" if np.isnan(v) else format(v, floatfmt))
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    configure_logging("INFO", json_output=False)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    twin = DigitalTwin()

    batch = pooled_batch(args.episodes_per_scenario, args.seed, args.steps)
    result = twin.simulate(batch)
    observed = result.to_frame("observed")
    report = validate_telemetry(observed)
    report.raise_if_invalid()
    logger.info("dataset valid: %d rows, %d episodes", report.n_rows, report.n_episodes)

    risk = scenario_risk_summary(observed)
    late = (
        observed[observed["timestep"] >= args.steps - 120]
        .groupby("scenario")["failure_risk"].mean().reindex(risk.index)
    )
    risk.insert(1, "mean_last_2h", late)
    variables = variable_summary(observed)
    corr = correlation_matrix(observed)

    edge_pairs = [(e.source, e.target, "ground-truth edge") for e in contemporaneous_edges()
                  if e.target not in ("failure_event",)]
    contrast = [(s, t, "contrast pair") for s, t in CONTRAST_PAIRS]
    edges = observational_vs_interventional(twin, batch, observed, edge_pairs + contrast)

    rankings: dict[str, pd.DataFrame] = {}
    for scenario in ScenarioName:
        ranking = compare_interventions(scenario, CANDIDATES, n_episodes=args.episodes_per_scenario,
                                        seed=args.seed, n_steps=args.steps)
        rankings[scenario.value] = ranking.table().drop(columns=["interventions"])

    risk.to_csv(args.out_dir / "scenario_risk_summary.csv")
    variables.to_csv(args.out_dir / "variable_summary.csv")
    corr.to_csv(args.out_dir / "correlation_matrix_spearman.csv")
    edges.to_csv(args.out_dir / "observational_vs_interventional.csv", index=False)
    summary: dict[str, Any] = {
        "seed": args.seed,
        "episodes_per_scenario": args.episodes_per_scenario,
        "steps": args.steps,
        "scenario_risk": json.loads(risk.to_json(orient="index")),
        "intervention_rankings": {k: json.loads(v.to_json(orient="records")) for k, v in rankings.items()},
    }
    (args.out_dir / "validation_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    md = [
        "# CausalTwin Phase 1 - Simulator Validation Report",
        "",
        f"Generated by `scripts/validate_simulator.py --episodes-per-scenario {args.episodes_per_scenario} "
        f"--steps {args.steps} --seed {args.seed}`. All numbers are computed from freshly simulated data; "
        "they describe the synthetic digital twin only.",
        "",
        f"Dataset: {report.n_rows} rows, {report.n_episodes} episodes, schema/range validation: "
        f"{'PASSED' if report.ok else 'FAILED'}.",
        "",
        "## 1. Failure risk and failure events by scenario",
        "",
        "`failure_risk` = P(failure within the next 60 min). `mean_last_2h` is the mean over the final 120 steps, "
        "after faults have progressed.",
        "",
        to_markdown(risk.reset_index()[["scenario", "mean", "mean_last_2h", "50%", "95%", "max",
                                         "events_per_episode", "episodes_with_event"]]),
        "",
        "## 2. Variable ranges (observed telemetry, pooled)",
        "",
        to_markdown(variables.reset_index()[["variable", "unit", "min", "p05", "mean", "p95", "max"]]),
        "",
        "## 3. Correlation matrix (Spearman, pooled) - descriptive only",
        "",
        "Correlations mix causal effects, common causes, feedback control and scenario pooling. "
        "They are **not** evidence of causal relationships.",
        "",
        to_markdown(corr.reset_index().rename(columns={"index": "variable"}), ".2f"),
        "",
        "## 4. Observational association vs. interventional effect",
        "",
        "`interventional_effect` = (E[Y | do(X=q75)] - E[Y | do(X=q25)]) / (q75 - q25) from paired simulations "
        "(shared exogenous noise) over all scenarios; `observational_slope` is the pooled OLS slope of Y on X. "
        "Rows marked `contrast pair` are not direct edges.",
        "",
        "How to read this table:",
        "",
        "- The interventional column is a **total** effect: it includes every causal path from X to Y, "
        "including the lagged feedback path through the coolant controller "
        "(`outlet_temperature[t-1] -> coolant_command[t]`). For an edge X -> Y it can therefore differ "
        "from the direct effect, and even in sign (e.g. forcing a higher outlet temperature makes the "
        "controller deliver more coolant, which lowers the low-flow risk term).",
        "- `coolant_command -> outlet_temperature`: strongly *positively* correlated in observational data "
        "because the controller opens the pump when the machine is hot, while the interventional effect "
        "is strongly *negative* (more coolant cools the machine). Likewise `coolant_command -> "
        "effective_coolant_flow` has a negative pooled slope because the controller saturates exactly "
        "when blockage or pump wear have cut the flow.",
        "- Contrast pairs with `target_is_descendant = False` are correlated through common causes "
        "(load, wear) but have exactly zero interventional effect in the paired simulation.",
        "- Effects on `failure_risk` are small per unit when the interquartile range of X lies in the "
        "healthy, flat part of the logistic risk model.",
        "",
        to_markdown(edges),
        "",
        "## 5. Intervention-induced risk changes (paired, intervention from step 360)",
        "",
        "Absolute risk reduction (ARR) of window-mean failure risk over steps [360, 720); "
        "95% CI from the paired t-distribution across episodes (simulator Monte Carlo variation only).",
        "",
    ]
    for scenario, table in rankings.items():
        md += [f"### {scenario}", "", to_markdown(table), ""]
    args.report.write_text("\n".join(md), encoding="utf-8")
    logger.info("wrote %s and %s", args.report, args.out_dir)
    print(risk[["mean", "mean_last_2h", "95%", "events_per_episode"]].round(4).to_string())
    print()
    print(edges[edges["relation"] == "contrast pair"].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
