"""Report plots drawn only from experiment output tables (no illustrative values).

Requires matplotlib (installed with the ``discovery`` extra). Colors: a fixed
categorical order (validated for color-vision deficiency) for scenarios and a
blue <-> gray <-> red diverging map for signed standardized effects.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

SCENARIO_COLORS = {  # fixed order, never cycled
    "NORMAL_OPERATION": "#257de0", "COOLING_BLOCKAGE": "#f47230", "PUMP_DEGRADATION": "#00b894",
    "BEARING_WEAR": "#f2a600", "OVERLOAD_CONDITION": "#ee7fac",
}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def _mpl():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.titlesize": 10, "axes.titlecolor": INK,
                         "axes.spines.top": False, "axes.spines.right": False})
    cmap = LinearSegmentedColormap.from_list("blue_gray_red", ["#1b64be", "#efefef", "#dc3c3d"])
    return plt, cmap


def response_heatmap(table: pd.DataFrame, path: Path, horizons: Sequence[int] = (0, 1, 15)) -> Path:
    """Median (across scenarios) standardized total response, latent view, per horizon."""
    plt, cmap = _mpl()
    t = table[table["view"] == "latent"]
    sources = list(dict.fromkeys(t["source"]))
    targets = list(dict.fromkeys(t["target"]))
    fig, axes = plt.subplots(1, len(horizons), figsize=(5.2 * len(horizons), 5.6), constrained_layout=True)
    vmax = 1.0
    for ax, h in zip(np.atleast_1d(axes), horizons, strict=True):
        m = (t[t["horizon"] == h].groupby(["source", "target"])["standardized_effect"].median()
             .unstack().reindex(index=sources, columns=targets))
        imposed = t[(t["horizon"] == h) & t["is_imposed_contrast"]][["source", "target"]]
        for s, tg in imposed.itertuples(index=False):
            m.loc[s, tg] = np.nan
        im = ax.imshow(np.clip(m.to_numpy(float), -vmax, vmax), cmap=cmap, vmin=-vmax, vmax=vmax, aspect="auto")
        ax.set_xticks(range(len(targets)), targets, rotation=90, fontsize=7)
        ax.set_yticks(range(len(sources)), sources, fontsize=7)
        ax.set_title(f"horizon h = {h} step(s) after the pulse")
        ax.set_xlabel("response variable (target)")
        if ax is np.atleast_1d(axes)[0]:
            ax.set_ylabel("pulsed variable (source)")
    cb = fig.colorbar(im, ax=axes, shrink=0.7)
    cb.set_label("median standardized total response\n(effect / scenario SD; clipped at ±1; blank = imposed)")
    fig.suptitle("Intervention-response matrix: do(X = q80) − do(X = q20), one-step pulse, latent states "
                 "(total effects, not direct edges)", color=INK)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def action_effects_plot(effects: pd.DataFrame, path: Path) -> Path:
    """Absolute risk reduction with 95% t-intervals, per action and scenario."""
    plt, _ = _mpl()
    e = effects[effects["scenario"] != "POOLED"]
    actions = list(dict.fromkeys(e["action_id"]))
    scen = [s for s in SCENARIO_COLORS if s in set(e["scenario"])]
    fig, ax = plt.subplots(figsize=(11, 4.8), constrained_layout=True)
    width = 0.8 / len(scen)
    for k, s in enumerate(scen):
        g = e[e["scenario"] == s].set_index("action_id").reindex(actions)
        x = np.arange(len(actions)) + (k - (len(scen) - 1) / 2) * width
        y = g["absolute_risk_reduction"].to_numpy(float)
        err = np.vstack([y - g["ci95_low"].to_numpy(float), g["ci95_high"].to_numpy(float) - y])
        ax.bar(x, y, width * 0.9, color=SCENARIO_COLORS[s], label=s, edgecolor="white", linewidth=0.5)
        ax.errorbar(x, y, yerr=err, fmt="none", ecolor=INK, elinewidth=0.8, capsize=1.5)
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.set_xticks(range(len(actions)), [a.replace("_COMMAND_", "_COMMAND\n").replace("_LOAD_", "_LOAD\n") for a in actions], fontsize=8)
    ax.set_ylabel("absolute risk reduction\n(baseline − action, window-mean failure_risk)")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, ncols=5, loc="upper center", bbox_to_anchor=(0.5, -0.11), fontsize=8)
    ax.set_title("Sustained actions from step 360, scenario by scenario (bars below 0 = action increases risk; "
                 "95% paired t-intervals)")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def pulse_curves(table: pd.DataFrame, pairs: Sequence[tuple[str, str]], path: Path) -> Path:
    """Standardized total response vs horizon for selected source -> target pairs, one line per scenario."""
    plt, _ = _mpl()
    t = table[table["view"] == "latent"]
    n = len(pairs)
    cols = min(3, n)
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(4.2 * cols, 3.2 * rows), constrained_layout=True, squeeze=False)
    for ax, (s, tg) in zip(axes.flat, pairs, strict=False):
        g = t[(t["source"] == s) & (t["target"] == tg)]
        for sc, color in SCENARIO_COLORS.items():
            d = g[g["scenario"] == sc].sort_values("horizon")
            if d.empty:
                continue
            x = np.arange(len(d))
            ax.plot(x, d["standardized_effect"], color=color, linewidth=1.6, marker="o", markersize=3.5, label=sc)
            ax.fill_between(x, d["standardized_ci95_low"], d["standardized_ci95_high"], color=color, alpha=0.15,
                            linewidth=0)
        ax.axhline(0, color=INK2, linewidth=0.7)
        hs = sorted(g["horizon"].unique())
        ax.set_xticks(range(len(hs)), [str(h) for h in hs])
        ax.set_xlabel("horizon (steps after pulse)")
        ax.set_ylabel("standardized total response")
        ax.set_title(f"do({s}) → {tg}", fontsize=9)
        ax.grid(axis="y", color=GRID, linewidth=0.6)
    for ax in list(axes.flat)[n:]:
        ax.set_visible(False)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncols=5, frameon=False, fontsize=8, bbox_to_anchor=(0.5, -0.04))
    fig.suptitle("Pulse-response curves (latent, mean ± 95% CI; x axis is not to scale)", color=INK)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def correlation_vs_intervention_plot(assoc: pd.DataFrame, path: Path) -> Path:
    """Pooled observational Spearman next to the sign and size of the sustained interventional effect."""
    plt, _ = _mpl()
    t = assoc[(assoc["scenario"] == "POOLED") & (assoc["effect_type"] == "sustained_total_response_per_unit")]
    labels = [f"{r.source} → {r.target}" for r in t.itertuples()]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 0.45 * len(t) + 1.6), sharey=True, constrained_layout=True)
    y = np.arange(len(t))
    a1.barh(y, t["observational_spearman"], color="#257de0", height=0.6)
    a1.set_xlim(-1, 1)
    a1.axvline(0, color=INK2, linewidth=0.8)
    a1.set_title("Association: observational Spearman ρ\n(observed telemetry, pooled)")
    eff = t["effect_mean"].to_numpy(float)
    scale = np.abs(t[["ci95_low", "ci95_high", "effect_mean"]].to_numpy(float)).max(axis=1)
    scale[scale == 0] = 1.0
    norm = eff / scale
    colors = ["#666666" if z else ("#1b64be" if v < 0 else "#dc3c3d") for v, z in zip(eff, t["exact_zero"], strict=True)]
    a2.barh(y, norm, color=colors, height=0.6)
    for yi, (v, lo, hi, z) in enumerate(zip(eff, t["ci95_low"], t["ci95_high"], t["exact_zero"], strict=True)):
        txt = "exactly 0 in every episode" if z else f"{v:+.3g} per unit  [{lo:.3g}, {hi:.3g}]"
        a2.text(0.02 if v <= 0 else -0.02, yi, txt, va="center", ha="left" if v <= 0 else "right", fontsize=7.5,
                color=INK)
    a2.set_xlim(-1.05, 1.05)
    a2.axvline(0, color=INK2, linewidth=0.8)
    a2.set_xticks([-1, 0, 1], ["negative", "0", "positive"])
    a2.set_title("Intervention: sustained do() contrast, per unit of source\n(sign and value; bar length normalised)")
    a1.set_yticks(y, labels, fontsize=8)
    a1.invert_yaxis()
    fig.suptitle("Correlation is not the causal effect (synthetic model)", color=INK)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
