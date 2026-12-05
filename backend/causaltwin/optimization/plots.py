"""Phase 4 plots, drawn only from computed decision tables (no illustrative values).

Status colors follow a reserved status palette (good / warning / serious /
critical, plus neutral gray) and every status is also written as a text label,
so color never carries the meaning alone.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from causaltwin.estimation.plots import GRID, INK, INK2, SCENARIO_COLORS, _mpl

STATUS_COLORS = {
    "RECOMMENDED": "#0aac23", "CONDITIONAL_RECOMMENDATION": "#fbb315", "POSSIBLE_BENEFIT": "#b8b8b8",
    "NEGLIGIBLE_BENEFIT": "#d4d4d4", "NO_BENEFIT_DETECTED": "#d4d4d4", "INSUFFICIENT_EVIDENCE": "#d4d4d4",
    "REJECTED_HARMFUL": "#dc3c3d", "REJECTED_CONSTRAINT": "#f18a59",
}
SHORT = {"RECOMMENDED": "recommended", "CONDITIONAL_RECOMMENDATION": "conditional", "POSSIBLE_BENEFIT": "possible",
         "NEGLIGIBLE_BENEFIT": "negligible", "NO_BENEFIT_DETECTED": "no benefit", "INSUFFICIENT_EVIDENCE": "insufficient",
         "REJECTED_HARMFUL": "harmful", "REJECTED_CONSTRAINT": "limit"}


def _action_label(a: str) -> str:
    """Two-line tick label (first word / rest) so adjacent action names never collide."""
    return a.replace("_", "\n", 1)


def scenario_rankings_plot(cells: pd.DataFrame, path: Path) -> Path:
    """Small multiples: per scenario, each action's risk reduction with envelope and decision bounds."""
    plt, _ = _mpl()
    scen = [s for s in SCENARIO_COLORS if s in set(cells["scenario"])]
    fig, axes = plt.subplots(1, len(scen), figsize=(3.4 * len(scen), 4.2), sharey=True, constrained_layout=True)
    actions = list(dict.fromkeys(cells["action_id"]))
    for ax, s in zip(np.atleast_1d(axes), scen, strict=True):
        g = cells[cells["scenario"] == s].set_index("action_id").reindex(actions)
        y = np.arange(len(actions))[::-1]
        for yi, (_, r) in zip(y, g.iterrows(), strict=True):
            c = STATUS_COLORS.get(r["status"], "#d4d4d4")
            ax.plot([r["decision_lower"], r["decision_upper"]], [yi, yi], color=INK2, lw=0.8, alpha=0.6)
            ax.plot([r["conservative_lower"], r["conservative_upper"]], [yi, yi], color=INK, lw=2.2)
            ax.scatter([r["mean_risk_reduction"]], [yi], s=40, color=c, edgecolor=INK, linewidth=0.6, zorder=3)
            ax.annotate(SHORT.get(r["status"], r["status"]), (r["conservative_upper"], yi), xytext=(4, 0),
                        textcoords="offset points", va="center", fontsize=7, color=INK2)
        ax.axvline(0, color=INK2, lw=0.8)
        ax.set_title(s, color=INK)
        ax.set_yticks(y, actions, fontsize=7.5)
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.set_xlabel("risk reduction (window-mean failure_risk)")
    fig.suptitle("Scenario-specific action evidence: dot = estimate (colour + label = status), thick bar = "
                 "conservative envelope, thin bar = decision bounds", fontsize=9.5)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def uncertainty_plot(diag: pd.DataFrame, path: Path) -> Path:
    """t, bootstrap, envelope and decision intervals for every action-scenario estimate."""
    plt, _ = _mpl()
    d = diag.copy()
    d["label"] = d["action_id"] + " | " + d["scenario"]
    d = d.sort_values(["scenario", "action_id"], key=lambda c: c.map({s: i for i, s in enumerate(SCENARIO_COLORS)})
                      if c.name == "scenario" else c)
    fig, ax = plt.subplots(figsize=(9, 0.22 * len(d) + 1.5), constrained_layout=True)
    y = np.arange(len(d))[::-1]
    for yi, (_, r) in zip(y, d.iterrows(), strict=True):
        col = SCENARIO_COLORS[r["scenario"]]
        ax.plot([r["decision_lower"], r["decision_upper"]], [yi, yi], color=col, lw=0.8, alpha=0.5)
        ax.plot([r["t_ci_low"], r["t_ci_high"]], [yi + 0.15, yi + 0.15], color=INK, lw=1.4)
        ax.plot([r["bootstrap_ci_low"], r["bootstrap_ci_high"]], [yi - 0.15, yi - 0.15], color=INK2, lw=1.4)
        ax.scatter([r["mean_risk_reduction"]], [yi], s=14, color=col, edgecolor=INK, lw=0.4, zorder=3)
        tag = f"n={int(r['n_episodes'])} {r['reliability'].replace('_RELIABILITY', '').lower()}"
        ax.annotate(tag, (1.0, yi), xycoords=("axes fraction", "data"), xytext=(4, 0), textcoords="offset points",
                    va="center", fontsize=6.5, color=INK2, annotation_clip=False)
    ax.axvline(0, color=INK2, lw=0.8)
    ax.set_yticks(y, d["label"], fontsize=6.5)
    ax.set_xscale("symlog", linthresh=0.005)
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_xlabel("risk reduction (symlog scale; linear within ±0.005)")
    ax.set_title("Final-evidence intervals: black = t, gray = bootstrap (offset),\n"
                 "faint coloured = decision bounds; dot coloured by scenario", fontsize=9.5)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def scenario_action_heatmap(cells: pd.DataFrame, path: Path) -> Path:
    """Decision lower bound per scenario × action, with status label in every cell."""
    plt, cmap = _mpl()
    scen = [s for s in SCENARIO_COLORS if s in set(cells["scenario"])]
    actions = list(dict.fromkeys(cells["action_id"]))
    m = cells.pivot(index="scenario", columns="action_id", values="decision_lower").reindex(index=scen, columns=actions)
    st = cells.pivot(index="scenario", columns="action_id", values="status").reindex(index=scen, columns=actions)
    v = float(np.nanmax(np.abs(m.to_numpy())))
    fig, ax = plt.subplots(figsize=(10.5, 4.2), constrained_layout=True)
    im = ax.imshow(m.to_numpy(), cmap=cmap.reversed(), vmin=-v, vmax=v, aspect="auto")
    for i in range(len(scen)):
        for j in range(len(actions)):
            val = m.iat[i, j]
            ax.text(j, i, f"{val:+.3f}\n{SHORT.get(st.iat[i, j], st.iat[i, j])}", ha="center", va="center",
                    fontsize=7, color=INK)
    ax.set_xticks(range(len(actions)), [_action_label(a) for a in actions], fontsize=7.5)
    ax.set_yticks(range(len(scen)), scen, fontsize=8)
    cb = fig.colorbar(im, ax=ax, shrink=0.8)
    cb.set_label("decision lower bound of risk reduction\n(red = harm, blue = benefit)")
    ax.set_title("Scenario × action: decision lower bound and status")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def robust_plot(robust: pd.DataFrame, path: Path) -> Path:
    """Robust scenario sets × actions: min-over-scenarios decision lower bound, status, selected action."""
    from matplotlib.colors import SymLogNorm

    plt, cmap = _mpl()
    reqs = list(dict.fromkeys(robust["request"]))
    actions = [a for a in dict.fromkeys(robust["action_id"]) if a != "NO_INTERVENTION"]
    r = robust[robust["action_id"] != "NO_INTERVENTION"]
    m = r.pivot(index="request", columns="action_id", values="objective").reindex(index=reqs, columns=actions)
    st = r.pivot(index="request", columns="action_id", values="status").reindex(index=reqs, columns=actions)
    sel = r.pivot(index="request", columns="action_id", values="selected").reindex(index=reqs, columns=actions)
    dec = r.drop_duplicates("request").set_index("request")["decision"].reindex(reqs)
    v = float(np.nanmax(np.abs(m.to_numpy())))
    fig, ax = plt.subplots(figsize=(11, 0.42 * len(reqs) + 1.6), constrained_layout=True)
    im = ax.imshow(m.to_numpy(), cmap=cmap.reversed(), norm=SymLogNorm(linthresh=0.01, vmin=-v, vmax=v),
                   aspect="auto")
    for i in range(len(reqs)):
        for j in range(len(actions)):
            star = "★ " if bool(sel.iat[i, j]) else ""
            ax.text(j, i, f"{star}{m.iat[i, j]:+.4f}\n{SHORT.get(st.iat[i, j], st.iat[i, j])}", ha="center",
                    va="center", fontsize=6.3, color=INK, fontweight="bold" if star else "normal")
    labels = [q.replace("robust:", "").replace("_OPERATION", "").replace("_CONDITION", "").replace(
        "_DEGRADATION", "").replace("COOLING_", "").replace("_WEAR", "").replace(";", " + ")
        + f"  [{SHORT.get(dec[q], dec[q]) if dec[q] in SHORT else dec[q].lower()}]" for q in reqs]
    ax.set_yticks(range(len(reqs)), labels, fontsize=7)
    ax.set_xticks(range(len(actions)), [_action_label(a) for a in actions], fontsize=7.5)
    ax.xaxis.tick_top()
    cb = fig.colorbar(im, ax=ax, shrink=0.7)
    cb.set_label("min over the set of the decision lower bound\n(symlog colour; red = harm, blue = benefit)")
    ax.set_title("Robust (maximin) comparison per plausible-scenario set. ★ = selected action; "
                 "[decision] after each set", fontsize=9.5)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def pareto_plot(points: list[dict[str, Any]], burden: str, unit: str, path: Path) -> Path:
    plt, _ = _mpl()
    fig, ax = plt.subplots(figsize=(6.5, 4.5), constrained_layout=True)
    for p in points:
        c = "#0aac23" if p["pareto_optimal"] else "#b8b8b8"
        ax.scatter(p[burden], p["conservative_risk_benefit"], s=40, color=c, edgecolor=INK, lw=0.5)
        ax.annotate(p["action_id"] + (" (Pareto)" if p["pareto_optimal"] else ""), (p[burden],
                    p["conservative_risk_benefit"]), xytext=(4, 3), textcoords="offset points", fontsize=7)
    ax.set_xlabel(f"{burden} ({unit}) — operator-supplied")
    ax.set_ylabel("conservative risk benefit")
    ax.grid(color=GRID, lw=0.6)
    ax.set_title("Risk benefit vs operator burden (Pareto)")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
