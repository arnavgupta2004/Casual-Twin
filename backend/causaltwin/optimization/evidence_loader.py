"""Loading and validating saved evidence.

Two packages are read:

* the **Phase 3 evidence package** (``docs/causal_evidence_artifacts/`` or a
  regenerated ``data/generated/causal_evidence/``): exploratory action study,
  downstream changes, pulse response matrix, candidate audit, scenario votes;
* the **Phase 4 optimization package** written by ``scripts/run_optimizer.py``
  (confirmatory action effects, reliability diagnostics, variable extremes,
  supporting evidence). The API decides from this package; it never simulates
  inside a request.

A missing file, missing column, non-finite value, incomplete scenario/action
coverage, inconsistent episode count, changed intervention template or a
different simulator fingerprint raises :class:`EvidenceError`. Evaluation-only
files are never opened, and an input that carries ground-truth columns is
rejected.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from causaltwin.estimation.action_catalog import ACTION_INDEX
from causaltwin.estimation.config import SCENARIOS
from causaltwin.estimation.serialization import model_specification_fingerprint
from causaltwin.optimization.config import (
    ACTION_IDS,
    FORBIDDEN_COLUMNS,
    FORBIDDEN_INPUT_FILES,
    PHASE3_INPUT_FILES,
    RESPONSE_MATRIX_FILES,
)


class EvidenceError(ValueError):
    """The evidence package is missing, malformed or inconsistent; no recommendation is produced."""


PHASE3_COLUMNS: dict[str, tuple[str, ...]] = {
    "action_effects.csv": ("scenario", "action_id", "intervention_variable", "intervention_value", "n_episodes",
                           "baseline_mean_risk", "intervened_mean_risk", "absolute_risk_reduction", "ci95_low",
                           "ci95_high", "bootstrap_ci95_low", "bootstrap_ci95_high", "effect_direction"),
    "action_effects_per_episode.csv": ("scenario", "action_id", "episode_id", "baseline_mean_risk",
                                       "intervened_mean_risk", "risk_reduction"),
    "action_downstream_changes.csv": ("scenario", "action_id", "variable", "unit", "baseline_window_mean",
                                      "intervened_window_mean", "mean_change", "ci95_low", "ci95_high"),
    "scenario_heterogeneity.csv": ("action_id", "worst_case_scenario", "worst_case_risk_reduction",
                                   "n_scenarios_helps", "n_scenarios_harms"),
    "candidate_edge_audit.csv": ("candidate_id", "original_lag", "tested_source", "tested_target", "tested_horizon",
                                 "classification", "scenarios_detected", "scenario_vote_count", "provenance"),
    "per_scenario_edge_votes.csv": ("candidate_id", "n_scenarios_discovered", "scenario_votes_available"),
    "response_matrix": ("view", "scenario", "source", "target", "horizon", "effect_mean", "response_status"),
}
FINITE_COLUMNS: dict[str, tuple[str, ...]] = {
    "action_effects.csv": ("baseline_mean_risk", "intervened_mean_risk", "absolute_risk_reduction", "ci95_low",
                           "ci95_high", "bootstrap_ci95_low", "bootstrap_ci95_high", "n_episodes"),
    "action_effects_per_episode.csv": ("baseline_mean_risk", "intervened_mean_risk", "risk_reduction"),
    "action_downstream_changes.csv": ("baseline_window_mean", "intervened_window_mean", "mean_change"),
}


def _read_csv(path: Path, name: str) -> pd.DataFrame:
    if path.name in FORBIDDEN_INPUT_FILES:
        raise EvidenceError(f"{path.name} is evaluation-only and must not be used for decisions")
    try:
        frame = pd.read_csv(path)
    except Exception as exc:  # pragma: no cover - parser errors vary
        raise EvidenceError(f"{name}: unreadable CSV ({exc})") from exc
    leaked = FORBIDDEN_COLUMNS & set(frame.columns)
    if leaked:
        raise EvidenceError(f"{name} contains evaluation-only columns {sorted(leaked)}")
    return frame


def _require_columns(frame: pd.DataFrame, name: str, columns: tuple[str, ...]) -> None:
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise EvidenceError(f"{name} is missing columns {missing}")


def _require_finite(frame: pd.DataFrame, name: str, columns: tuple[str, ...]) -> None:
    for c in columns:
        values = pd.to_numeric(frame[c], errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise EvidenceError(f"{name}: column {c} has missing or non-finite values")


def _require_coverage(frame: pd.DataFrame, name: str, scenarios: tuple[str, ...], actions: tuple[str, ...]) -> None:
    have = set(zip(frame["scenario"], frame["action_id"], strict=True))
    missing = [(s, a) for s in scenarios for a in actions if (s, a) not in have]
    if missing:
        raise EvidenceError(f"{name} lacks {len(missing)} scenario-action combinations, e.g. {missing[:3]}")


def _check_fingerprint(meta: dict[str, Any], name: str) -> dict[str, str]:
    stored = meta.get("model_specification")
    current = model_specification_fingerprint()
    if not isinstance(stored, dict) or "simulation_parameters_sha256" not in stored:
        raise EvidenceError(f"{name}: run metadata has no model specification fingerprint")
    if stored["simulation_parameters_sha256"] != current["simulation_parameters_sha256"]:
        raise EvidenceError(f"{name}: evidence was generated with a different simulator parameterisation "
                            f"({stored['simulation_parameters_sha256']} vs current "
                            f"{current['simulation_parameters_sha256']})")
    return stored


def _check_templates(frame: pd.DataFrame, name: str) -> None:
    for r in frame.drop_duplicates("action_id").itertuples(index=False):
        t = ACTION_INDEX.get(r.action_id)
        if t is None:
            raise EvidenceError(f"{name}: unknown action {r.action_id}")
        if r.intervention_variable != t.variable or not np.isclose(float(r.intervention_value), t.value):
            raise EvidenceError(f"{name}: {r.action_id} was run as do({r.intervention_variable}="
                                f"{r.intervention_value}), but the catalogue defines do({t.variable}={t.value})")


# ---------------------------------------------------------------------------------------------
# Phase 3 evidence
# ---------------------------------------------------------------------------------------------


@dataclass
class Phase3Evidence:
    """Validated Phase 3 artifacts (exploratory evidence and supporting context)."""

    directory: Path
    action_effects: pd.DataFrame
    action_per_episode: pd.DataFrame
    downstream: pd.DataFrame
    heterogeneity: pd.DataFrame
    candidate_audit: pd.DataFrame
    edge_votes: pd.DataFrame
    response_matrix: pd.DataFrame
    metadata: dict[str, Any]
    files_read: list[str] = field(default_factory=list)

    def provenance(self) -> dict[str, Any]:
        return {"directory": str(self.directory), "files_read": self.files_read,
                "seeds": self.metadata.get("seeds"), "episodes_per_scenario": self.metadata.get("episodes_per_scenario"),
                "model_specification": self.metadata.get("model_specification"),
                "phase2_candidates": (self.metadata.get("input_data_provenance") or {}).get("phase2_candidates"),
                "scenario_votes_available": (self.metadata.get("input_data_provenance") or {}).get(
                    "scenario_votes_available")}


def load_phase3_evidence(directory: Path, scenarios: tuple[str, ...] = SCENARIOS,
                         actions: tuple[str, ...] = ACTION_IDS) -> Phase3Evidence:
    """Read and validate the Phase 3 evidence package in ``directory``."""
    directory = Path(directory)
    if not directory.is_dir():
        raise EvidenceError(f"Phase 3 evidence directory not found: {directory}")
    missing = [f for f in PHASE3_INPUT_FILES if not (directory / f).is_file()]
    matrix_file = next((f for f in RESPONSE_MATRIX_FILES if (directory / f).is_file()), None)
    if matrix_file is None:
        missing.append(" or ".join(RESPONSE_MATRIX_FILES))
    if missing:
        raise EvidenceError(f"Phase 3 evidence package incomplete; missing: {missing}")

    try:
        meta = json.loads((directory / "run_metadata.json").read_text())
    except json.JSONDecodeError as exc:
        raise EvidenceError(f"run_metadata.json is not valid JSON ({exc})") from exc
    for key in ("seeds", "episodes_per_scenario", "actions", "model_specification"):
        if key not in meta:
            raise EvidenceError(f"run_metadata.json lacks '{key}'")
    _check_fingerprint(meta, "Phase 3 evidence")
    if "actions" not in meta["seeds"]:
        raise EvidenceError("run_metadata.json does not record the action-study seed")

    frames = {f: _read_csv(directory / f, f) for f in PHASE3_INPUT_FILES if f.endswith(".csv")}
    matrix = _read_csv(directory / matrix_file, matrix_file)
    if "view" not in matrix.columns:  # compact latent-only copy
        matrix.insert(0, "view", "latent")
    frames["response_matrix"] = matrix
    for name, cols in PHASE3_COLUMNS.items():
        _require_columns(frames[name], name, cols)
    for name, cols in FINITE_COLUMNS.items():
        _require_finite(frames[name], name, cols)

    eff = frames["action_effects.csv"]
    per = frames["action_effects_per_episode.csv"]
    down = frames["action_downstream_changes.csv"]
    for name, f in (("action_effects.csv", eff), ("action_effects_per_episode.csv", per),
                    ("action_downstream_changes.csv", down)):
        _require_coverage(f, name, scenarios, actions)
    _check_templates(eff[eff["scenario"] != "POOLED"], "action_effects.csv")
    tmpl = {t["action_id"]: t for t in meta["actions"].get("templates", [])}
    for a in actions:
        t = tmpl.get(a)
        if t is None or t["variable"] != ACTION_INDEX[a].variable or not np.isclose(t["value"], ACTION_INDEX[a].value):
            raise EvidenceError(f"run_metadata.json action template for {a} does not match the catalogue")

    risks = per[["baseline_mean_risk", "intervened_mean_risk"]].to_numpy()
    if (risks < 0).any() or (risks > 1).any():
        raise EvidenceError("action_effects_per_episode.csv has risks outside [0, 1]")
    if not np.allclose(per["risk_reduction"], per["baseline_mean_risk"] - per["intervened_mean_risk"], atol=1e-9):
        raise EvidenceError("action_effects_per_episode.csv: risk_reduction != baseline - intervened")
    expected_n = int(meta["episodes_per_scenario"].get("actions", -1))
    counts = per.groupby(["scenario", "action_id"]).size()
    stated = eff[eff["scenario"] != "POOLED"].set_index(["scenario", "action_id"])["n_episodes"]
    for key, n in counts.items():
        if n != expected_n or int(stated.get(key, -1)) != n:
            raise EvidenceError(f"episode count mismatch for {key}: per-episode {n}, table "
                                f"{stated.get(key)}, metadata {expected_n}")
    if not set(scenarios) <= set(matrix["scenario"]):
        raise EvidenceError("response matrix does not cover every scenario")

    files = [*PHASE3_INPUT_FILES, matrix_file]
    return Phase3Evidence(directory, eff, per, down, frames["scenario_heterogeneity.csv"],
                          frames["candidate_edge_audit.csv"], frames["per_scenario_edge_votes.csv"], matrix, meta,
                          files)


# ---------------------------------------------------------------------------------------------
# Supporting (non-decisive) evidence per action
# ---------------------------------------------------------------------------------------------


def supporting_evidence(ev: Phase3Evidence) -> dict[str, dict[str, Any]]:
    """Observational-discovery and pulse-intervention context for each action's variable.

    This never decides a recommendation; it explains which mediated routes the
    data show. No direct-edge claim is made: ``failure_risk`` is not a
    discovery variable, so every action necessarily acts through mediators.
    """
    m = ev.response_matrix
    m = m[(m["view"] == "latent")]
    votes = ev.edge_votes.set_index("candidate_id")["n_scenarios_discovered"].to_dict()
    out: dict[str, dict[str, Any]] = {}
    for a in ACTION_IDS:
        var = ACTION_INDEX[a].variable
        rows = m[(m["source"] == var) & (m["target"] != var)]
        pulse_risk: dict[str, Any] = {}
        mediators: dict[str, list[str]] = {}
        for s, g in rows.groupby("scenario", sort=False):
            r = g[(g["target"] == "failure_risk") & (g["response_status"] == "DETECTED")]
            pulse_risk[s] = {"detected_horizons": sorted(int(h) for h in r["horizon"]),
                             "sign": None if r.empty else ("+" if r["effect_mean"].median() > 0 else "-")}
            det = g[(g["response_status"] == "DETECTED") & (g["target"] != "failure_risk")]
            mediators[s] = sorted(set(det["target"]))
        aud = ev.candidate_audit[ev.candidate_audit["tested_source"] == var]
        rel = [{"candidate_id": r.candidate_id, "tested_target": r.tested_target, "lag": int(r.original_lag),
                "tested_horizon": int(r.tested_horizon), "audit_classification": r.classification,
                "scenarios_with_interventional_support": None if pd.isna(r.scenarios_detected) else r.scenarios_detected,
                "phase2_scenario_votes": None if pd.isna(votes.get(r.candidate_id, np.nan)) else int(votes[r.candidate_id]),
                "phase2_provenance": r.provenance}
               for r in aud.itertuples(index=False)]
        out[a] = {
            "intervention_variable": var,
            "pulse_total_effect_on_failure_risk": pulse_risk,
            "pulse_detected_downstream_variables": mediators,
            "phase2_candidate_relationships_from_variable": rel,
            "evidence_types": {
                "OBSERVATIONAL_DISCOVERY_EVIDENCE": "Phase 2 candidate edges and per-scenario votes (supplementary)",
                "INTERVENTIONAL_TOTAL_EFFECT_EVIDENCE": "Phase 3 one-step pulse responses (supplementary)",
                "ACTION_LEVEL_RISK_REDUCTION_EVIDENCE": "sustained action experiments (primary)",
            },
            "direct_edge_to_failure_risk_claimed": False,
            "note": "failure_risk is not a discovery variable; the action's effect on risk is a total effect "
                    "through mediators, measured by the sustained action experiments.",
        }
    return out


# ---------------------------------------------------------------------------------------------
# Phase 4 optimization package (what the API decides from)
# ---------------------------------------------------------------------------------------------

PACKAGE_FILES: tuple[str, ...] = (
    "action_reliability_diagnostics.csv",
    "action_variable_effects.csv",
    "supporting_evidence.json",
    "run_metadata.json",
)
DIAGNOSTIC_COLUMNS: tuple[str, ...] = (
    "scenario", "action_id", "intervention_variable", "intervention_value", "evidence_stage", "seed", "n_episodes",
    "baseline_mean_risk", "intervened_mean_risk", "mean_risk_reduction", "sd", "se", "skewness",
    "excess_kurtosis", "zero_fraction", "median", "mad", "t_ci_low", "t_ci_high", "bootstrap_ci_low",
    "bootstrap_ci_high", "conservative_lower", "conservative_upper", "decision_lower", "decision_upper",
    "reliability", "reliability_flags",
)
VARIABLE_EFFECT_COLUMNS: tuple[str, ...] = (
    "scenario", "action_id", "variable", "unit", "baseline_window_mean", "intervened_window_mean", "mean_change",
    "ci_low", "ci_high", "intervened_mean_ci_low", "intervened_mean_ci_high", "intervened_peak_max",
    "intervened_trough_min", "baseline_peak_max", "baseline_trough_min", "n_episodes",
)


@dataclass
class OptimizationPackage:
    directory: Path
    diagnostics: pd.DataFrame
    variable_effects: pd.DataFrame
    supporting: dict[str, Any]
    metadata: dict[str, Any]

    @property
    def scenarios(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(self.diagnostics["scenario"]))

    def row(self, scenario: str, action_id: str) -> pd.Series:
        r = self.diagnostics[(self.diagnostics["scenario"] == scenario) & (self.diagnostics["action_id"] == action_id)]
        if r.empty:
            raise EvidenceError(f"no evidence for {action_id} in {scenario}")
        return r.iloc[0]


def load_optimization_package(directory: Path) -> OptimizationPackage:
    """Read and validate a package written by ``scripts/run_optimizer.py``."""
    directory = Path(directory)
    if not directory.is_dir():
        raise EvidenceError(f"optimization package not found: {directory} (run scripts/run_optimizer.py)")
    missing = [f for f in PACKAGE_FILES if not (directory / f).is_file()]
    if missing:
        raise EvidenceError(f"optimization package incomplete; missing: {missing}")
    meta = json.loads((directory / "run_metadata.json").read_text())
    _check_fingerprint(meta, "optimization package")
    diag = _read_csv(directory / "action_reliability_diagnostics.csv", "action_reliability_diagnostics.csv")
    var = _read_csv(directory / "action_variable_effects.csv", "action_variable_effects.csv")
    _require_columns(diag, "action_reliability_diagnostics.csv", DIAGNOSTIC_COLUMNS)
    _require_columns(var, "action_variable_effects.csv", VARIABLE_EFFECT_COLUMNS)
    _require_finite(diag, "action_reliability_diagnostics.csv",
                    ("n_episodes", "mean_risk_reduction", "conservative_lower", "conservative_upper",
                     "decision_lower", "decision_upper"))
    _require_finite(var, "action_variable_effects.csv", ("baseline_window_mean", "intervened_window_mean",
                                                         "intervened_peak_max", "intervened_trough_min"))
    scen = tuple(dict.fromkeys(diag["scenario"]))
    _require_coverage(diag, "action_reliability_diagnostics.csv", scen, ACTION_IDS)
    if diag.duplicated(["scenario", "action_id"]).any():
        raise EvidenceError("action_reliability_diagnostics.csv has duplicate scenario-action rows")
    _check_templates(diag, "action_reliability_diagnostics.csv")
    supporting = json.loads((directory / "supporting_evidence.json").read_text())
    return OptimizationPackage(directory, diag, var, supporting, meta)
