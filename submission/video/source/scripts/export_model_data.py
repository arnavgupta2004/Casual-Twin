"""Export real CausalTwin model trajectories used by the film's animations.

Every curve in the motion graphics comes from the synthetic structural causal model in
backend/causaltwin (no hand-drawn data). Run with the project venv:
    .venv/bin/python submission/video/source/scripts/export_model_data.py
"""
import json
from pathlib import Path

import numpy as np
from causaltwin.estimation.action_catalog import get_action
from causaltwin.simulator.digital_twin import DigitalTwin
from causaltwin.simulator.episodes import build_batch
from scipy.stats import spearmanr

OUT = Path(__file__).resolve().parents[1] / "data" / "model_trajectories.json"
VARS = ["outlet_temperature", "coolant_pressure", "coolant_command", "failure_risk",
        "effective_coolant_flow", "blockage_index", "vibration", "bearing_temperature", "motor_current"]
SEED, ONSET, N_STEPS, N_EP = 9191, 360, 720, 8

twin = DigitalTwin()


def run(scenario, interventions=()):
    batch = build_batch(scenario, N_EP, SEED, n_steps=N_STEPS)
    res = twin.simulate(batch, interventions)
    return res


def series(res, view="latent", ep=0):
    df = res.to_frame(view)
    if "episode_id" in df.columns:
        eid = df["episode_id"].unique()[ep]
        df = df[df["episode_id"] == eid]
    return {v: [round(float(x), 5) for x in df[v].to_numpy()] for v in VARS if v in df.columns}


out = {"meta": {"seed": SEED, "onset_step": ONSET, "n_steps": N_STEPS, "source": "causaltwin.simulator.DigitalTwin (synthetic SCM)",
                "note": "Synthetic model trajectories; not real equipment data."}}
base = run("COOLING_BLOCKAGE")
cool = run("COOLING_BLOCKAGE", [get_action("COOLANT_COMMAND_100").intervention(ONSET)])
clean = run("COOLING_BLOCKAGE", [get_action("CLEAN_EXCHANGER").intervention(ONSET)])
out["blockage"] = {"baseline": [], "coolant_100": [], "clean_exchanger": []}
for ep in range(N_EP):
    out["blockage"]["baseline"].append(series(base, ep=ep))
    out["blockage"]["coolant_100"].append(series(cool, ep=ep))
    out["blockage"]["clean_exchanger"].append(series(clean, ep=ep))

# observational association, pooled over scenarios (observed view), subsampled for a scatter
xs, ys = [], []
for sc in ["NORMAL_OPERATION", "COOLING_BLOCKAGE", "PUMP_DEGRADATION", "BEARING_WEAR", "OVERLOAD_CONDITION"]:
    df = run(sc).to_frame("observed")
    xs += df["coolant_command"].tolist(); ys += df["outlet_temperature"].tolist()
xs, ys = np.array(xs), np.array(ys)
rho = spearmanr(xs, ys).statistic
idx = np.random.default_rng(0).choice(len(xs), 1400, replace=False)
out["scatter"] = {"coolant_command": [round(float(v), 4) for v in xs[idx]],
                  "outlet_temperature": [round(float(v), 3) for v in ys[idx]],
                  "spearman_this_sample": round(float(rho), 4),
                  "note": "Subsample for display. The committed Phase 3 pooled value is Spearman +0.982."}
OUT.write_text(json.dumps(out))
print("wrote", OUT, f"spearman(sample)={rho:.3f}")
for k in ("baseline", "coolant_100", "clean_exchanger"):
    e = out["blockage"][k]
    print(k, "pressure", np.mean([np.mean(x["coolant_pressure"][ONSET:]) for x in e]).round(3),
          "temp", np.mean([np.mean(x["outlet_temperature"][ONSET:]) for x in e]).round(2),
          "risk", np.mean([np.mean(x["failure_risk"][ONSET:]) for x in e]).round(3))


# ---- committed artifacts used by the film (copied verbatim / filtered, never altered)
import csv
import gzip

REPO = Path(__file__).resolve().parents[4]
art = {}
gt = json.loads((REPO / "data/metadata/ground_truth_dag.json").read_text())
art["nodes"] = [{"name": n["name"], "subsystem": n["subsystem"], "role": n["role"]} for n in gt["nodes"]]
art["true_edges_lag0"] = [[e["source"], e["target"]] for e in gt["contemporaneous_edges"]]
with open(REPO / "docs/discovery_artifacts/benchmark_seed42_e50/edge_evaluation.csv") as fh:
    ev = list(csv.DictReader(fh))
art["edge_evaluation_lag0"] = [{"source": r["source"] or r["true_source"], "target": r["target"] or r["true_target"],
                                "mark": r["mark"], "status": r["status"], "orientation": r["orientation"]} for r in ev if r["lag"] == "0"]
art["benchmark"] = {"lag0": {"tp": 17, "fp": 14, "fn": 2, "precision": 0.55, "recall": 0.89},
                    "lag1": {"tp": 10, "fp": 42, "fn": 1, "precision": 0.19, "recall": 0.91},
                    "source": "docs/discovery_results.md, docs/discovery_artifacts/benchmark_seed42_e50/edge_evaluation.csv"}
with gzip.open(REPO / "docs/optimization_artifacts/action_effects_confirmatory_per_episode.csv.gz", "rt") as fh:
    pe = list(csv.DictReader(fh))
art["per_episode_clean_exchanger_blockage"] = []
for r in pe:
    if r["scenario"] == "COOLING_BLOCKAGE" and r["action_id"] == "CLEAN_EXCHANGER":
        art["per_episode_clean_exchanger_blockage"].append(round(float(r["risk_reduction"]), 5))
(OUT.parent / "artifacts.json").write_text(json.dumps(art))
print("artifacts:", len(art["nodes"]), "nodes,", len(art["edge_evaluation_lag0"]), "lag-0 edges,",
      len(art["per_episode_clean_exchanger_blockage"]), "per-episode effects")
